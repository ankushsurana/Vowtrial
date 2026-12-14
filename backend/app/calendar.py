"""Primary-calendar OAuth, read tools and explicitly confirmed event creation."""
import base64
import hashlib
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, model_validator

SCOPES = ['https://www.googleapis.com/auth/calendar.events', 'https://www.googleapis.com/auth/calendar.freebusy']
BASE = 'https://www.googleapis.com/calendar/v3/'
HTTP = httpx.Client(transport=httpx.HTTPTransport(local_address='0.0.0.0') if os.name == 'nt' else None, timeout=10)

class EventDraft(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    start: datetime
    end: datetime | None = None
    timezone: str = 'Asia/Kolkata'
    location: str = Field(default='', max_length=300)
    @model_validator(mode='after')
    def valid(self):
        if self.end is None: self.end = self.start + timedelta(minutes=30)
        validate_range(self.start, self.end)
        try: ZoneInfo(self.timezone)
        except Exception: raise ValueError('Use an IANA timezone such as Asia/Kolkata')
        return self


def validate_range(start, end):
    if start.tzinfo is None or end.tzinfo is None or end <= start or end-start > timedelta(days=90):
        raise ValueError('Use offset-aware dates, with end after start and a range up to 90 days.')


def cipher():
    try: return Fernet(os.environ['GOOGLE_TOKEN_KEY'].encode())
    except (KeyError, ValueError): raise HTTPException(503, 'Configure GOOGLE_TOKEN_KEY on the backend.')


def configured():
    return all(os.getenv(k) for k in ('GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET','GOOGLE_TOKEN_KEY'))


def redirect_uri():
    return os.getenv('GOOGLE_REDIRECT_URI', 'http://localhost:8000/api/v1/calendar/oauth/callback')


def oauth_post(path, data):
    try: r = HTTP.post('https://oauth2.googleapis.com/'+path, data=data)
    except httpx.HTTPError: raise HTTPException(503, 'Google is unavailable. Please retry.')
    if not r.is_success: raise HTTPException(409, 'Google authorization failed. Reconnect Calendar.')
    return r.json() if r.content else {}


def store_tokens(uid, data):
    encrypted = cipher().encrypt(json.dumps(data).encode()).decode()
    with _db() as c:
        c.execute('INSERT OR REPLACE INTO calendar_connections VALUES(?,?)', (uid,encrypted))


def tokens(uid):
    with _db() as c: row = c.execute('SELECT tokens FROM calendar_connections WHERE user_id=?',(uid,)).fetchone()
    if not row: raise HTTPException(409, 'Connect Google Calendar first.')
    try: data = json.loads(cipher().decrypt(row['tokens'].encode()))
    except InvalidToken: raise HTTPException(503, 'Calendar encryption key changed. Reconnect Calendar.')
    if data['expires_at'] < time.time()+60:
        fresh = oauth_post('token', {'client_id':os.environ['GOOGLE_CLIENT_ID'],'client_secret':os.environ['GOOGLE_CLIENT_SECRET'],'refresh_token':data['refresh_token'],'grant_type':'refresh_token'})
        data.update(fresh);data['expires_at']=time.time()+fresh.get('expires_in',3600)
        encrypted=cipher().encrypt(json.dumps(data).encode()).decode()
        with _db() as c:
            if not c.execute('UPDATE calendar_connections SET tokens=? WHERE user_id=? AND tokens=?',(encrypted,uid,row['tokens'])).rowcount:
                raise HTTPException(409,'Calendar connection changed during refresh. Retry or reconnect.')
    return data


def google(uid, method, path, **kwargs):
    token = tokens(uid)['access_token']
    try: r = HTTP.request(method, BASE+path, headers={'Authorization':'Bearer '+token}, **kwargs)
    except httpx.HTTPError: raise HTTPException(503, 'Calendar request timed out. Retry to verify the result.')
    if not r.is_success:
        raise HTTPException(409 if r.status_code in (401,403,409) else 503, 'Google Calendar could not complete the request. Check connection and permissions, then retry.')
    return r.json() if r.content else {}


def events(uid, start, end):
    validate_range(start,end)
    result=[];page=None
    for _ in range(10):
        params={'timeMin':start.isoformat(),'timeMax':end.isoformat(),'singleEvents':'true','orderBy':'startTime','maxResults':250}
        if page:params['pageToken']=page
        data=google(uid,'GET','calendars/primary/events',params=params)
        result.extend({k:e.get(k) for k in ('id','summary','start','end','location','htmlLink')} for e in data.get('items',[]))
        page=data.get('nextPageToken')
        if not page:break
    return {'events':result,'truncated':bool(page)}


def availability(uid,start,end):
    validate_range(start,end)
    data=google(uid,'POST','freeBusy',json={'timeMin':start.isoformat(),'timeMax':end.isoformat(),'items':[{'id':'primary'}]})
    primary=data.get('calendars',{}).get('primary',{})
    if primary.get('errors') or 'busy' not in primary:raise HTTPException(503,'Availability could not be checked.')
    return {'busy':primary['busy'], 'note':'A calendar gap does not guarantee personal availability.'}


def prepare(uid, body):
    busy=availability(uid,body.start,body.end)['busy']
    aid=secrets.token_hex(16)
    with _db() as c:
        c.execute('INSERT INTO calendar_proposals VALUES(?,?,?,?,?,NULL)',(aid,uid,json.dumps(body.model_dump(mode='json') | {'_busy':busy}),time.time()+600,'pending'))
        _audit(c,uid,'calendar',aid,'proposed',{'title':body.title})
    return {'id':aid,'event':body.model_dump(mode='json'),'busy':busy,'expires_in':600}


def confirm(uid,aid):
    # Reserve atomically; provider-generated duplicates are avoided with a stable event ID.
    with _db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT * FROM calendar_proposals WHERE id=? AND user_id=?',(aid,uid)).fetchone()
        if not row:raise HTTPException(404,'Calendar proposal not found.')
        if row['result']:return json.loads(row['result'])
        if row['expires']<time.time():raise HTTPException(409,'Proposal expired. Review a new proposal.')
        if row['status'].startswith('saving:') and time.time()-float(row['status'].split(':')[1])<60:raise HTTPException(409,'This event is being saved. Retry shortly.')
        c.execute("UPDATE calendar_proposals SET status=? WHERE id=?",('saving:'+str(time.time()),aid))
    body=EventDraft.model_validate_json(row['payload'])
    event_id='a'+aid
    try:
        # Check for a successful earlier attempt before retrying an uncertain network result.
        token=tokens(uid)['access_token']
        try: existing=HTTP.get(BASE+'calendars/primary/events/'+event_id,headers={'Authorization':'Bearer '+token})
        except httpx.HTTPError: raise HTTPException(503,'Could not verify the event. Retry shortly.')
        if existing.status_code==200:result=existing.json()
        elif existing.status_code==404:
            latest_busy=availability(uid,body.start,body.end)['busy']
            if latest_busy!=json.loads(row['payload']).get('_busy',[]):
                raise HTTPException(409,'Calendar availability changed. Review a new event proposal before confirming.')
            result=google(uid,'POST','calendars/primary/events',json={'id':event_id,'summary':body.title,'location':body.location,'start':{'dateTime':body.start.isoformat(),'timeZone':body.timezone},'end':{'dateTime':body.end.isoformat(),'timeZone':body.timezone}},params={'sendUpdates':'none'})
        else:raise HTTPException(503,'Could not verify the event. Retry shortly.')
        safe={k:result.get(k) for k in ('id','summary','start','end','htmlLink')}
        with _db() as c:
            c.execute("UPDATE calendar_proposals SET status='saved',result=? WHERE id=?",(json.dumps(safe),aid))
            _audit(c,uid,'calendar',aid,'created',{'title':body.title,'google_event_id':result['id']})
        return safe
    except Exception:
        with _db() as c:c.execute("UPDATE calendar_proposals SET status='pending' WHERE id=?",(aid,))
        raise


def install_calendar(app,db,user,now,audit):
    global _db,_audit
    _db,_audit=db,audit
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS calendar_connections(user_id TEXT PRIMARY KEY,tokens TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS calendar_oauth(state TEXT PRIMARY KEY,user_id TEXT NOT NULL,verifier TEXT NOT NULL,expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS calendar_proposals(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,payload TEXT NOT NULL,expires REAL NOT NULL,status TEXT NOT NULL,result TEXT);''')
    @app.get('/api/v1/calendar/status')
    def status(uid:str=Depends(user)):
        with db() as c:connected=bool(c.execute('SELECT 1 FROM calendar_connections WHERE user_id=?',(uid,)).fetchone())
        return {'configured':configured(),'connected':connected,'redirect_uri':redirect_uri()}
    @app.post('/api/v1/calendar/connect')
    def connect(uid:str=Depends(user)):
        if not configured():raise HTTPException(503,'Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and GOOGLE_TOKEN_KEY in the backend environment.')
        cipher();state=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(48)
        with db() as c:
            c.execute('DELETE FROM calendar_oauth WHERE expires<?',(time.time(),))
            c.execute('INSERT INTO calendar_oauth VALUES(?,?,?,?)',(hashlib.sha256(state.encode()).hexdigest(),uid,verifier,time.time()+600))
        params={'client_id':os.environ['GOOGLE_CLIENT_ID'],'redirect_uri':redirect_uri(),'response_type':'code','scope':' '.join(SCOPES),'access_type':'offline','prompt':'consent','state':state,'code_challenge':base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('='),'code_challenge_method':'S256'}
        return {'url':'https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(params)}
    @app.get('/api/v1/calendar/oauth/callback')
    def callback(state:str='',code:str='',error:str='',uid:str=Depends(user)):
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM calendar_oauth WHERE state=? AND user_id=? AND expires>?',(hashlib.sha256(state.encode()).hexdigest(),uid,time.time())).fetchone()
            if not row:raise HTTPException(400,'Invalid or expired Google authorization state.')
            c.execute('DELETE FROM calendar_oauth WHERE state=?',(row['state'],))
        if error or not code:raise HTTPException(400,'Google Calendar access was not granted.')
        data=oauth_post('token',{'code':code,'client_id':os.environ['GOOGLE_CLIENT_ID'],'client_secret':os.environ['GOOGLE_CLIENT_SECRET'],'redirect_uri':redirect_uri(),'grant_type':'authorization_code','code_verifier':row['verifier']})
        if not set(SCOPES).issubset(set(data.get('scope','').split())) or not data.get('refresh_token'):raise HTTPException(400,'Grant both Calendar permissions and try again.')
        data['expires_at']=time.time()+data.get('expires_in',3600);store_tokens(uid,data)
        return RedirectResponse(os.getenv('FRONTEND_URL','http://localhost:5175')+'/?calendar=connected',status_code=303)
    @app.delete('/api/v1/calendar/disconnect')
    def disconnect(uid:str=Depends(user)):
        with db() as c:
            c.execute('DELETE FROM calendar_connections WHERE user_id=?',(uid,))
            c.execute('DELETE FROM calendar_oauth WHERE user_id=?',(uid,))
            c.execute('DELETE FROM calendar_proposals WHERE user_id=?',(uid,))
        return {'disconnected':True,'note':'Local credentials removed. You can revoke Google account access in Google Account permissions.'}
    @app.get('/api/v1/calendar/events')
    def listing(start:datetime,end:datetime,uid:str=Depends(user)):
        try:return events(uid,start,end)
        except ValueError as e:raise HTTPException(422,str(e))
    @app.get('/api/v1/calendar/availability')
    def free(start:datetime,end:datetime,uid:str=Depends(user)):
        try:return availability(uid,start,end)
        except ValueError as e:raise HTTPException(422,str(e))
    @app.post('/api/v1/calendar/proposals')
    def propose(body:EventDraft,uid:str=Depends(user)):return prepare(uid,body)
    @app.post('/api/v1/calendar/proposals/{aid}/confirm')
    def approve(aid:str,uid:str=Depends(user)):return confirm(uid,aid)
