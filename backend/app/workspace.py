"""Local continuity services shared by HTTP and voice; no external sends."""
import json
import secrets
from typing import Literal
from datetime import date, time, timedelta
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from urllib.parse import urlparse

Kind = Literal['goal', 'playbook', 'context', 'agreement', 'draft']
class Step(BaseModel):
    day: int = Field(default=1,ge=1,le=366)
    at: time | None = None
    minutes: int = Field(default=30,ge=1,le=1440)
    title: str = Field(min_length=1, max_length=300)
    done: bool = False
    due: date | None = None
    evidence: str = Field(default='', max_length=1000)
class Resource(BaseModel):
    title: str = Field(min_length=1,max_length=200)
    url: str = Field(pattern=r"^https://[^\s]+$",max_length=2000)

    @field_validator('url')
    @classmethod
    def valid_url(cls,value):
        parsed=urlparse(value)
        if not parsed.hostname or parsed.username or parsed.password:
            raise ValueError('Use a public HTTPS resource URL without credentials.')
        return value

class Responsibility(BaseModel):
    party: str = Field(min_length=1, max_length=200)
    action: str = Field(min_length=1, max_length=1000)
    deadline: str = Field(default='', max_length=200)
    confirmed: bool | None = None

class AgreementDetails(BaseModel):
    parties: list[str] = Field(default_factory=list, max_length=20)
    responsibilities: list[Responsibility] = Field(default_factory=list, max_length=30)
    deliverables: list[str] = Field(default_factory=list, max_length=30)
    deadlines: list[str] = Field(default_factory=list, max_length=30)
    dependencies: list[str] = Field(default_factory=list, max_length=30)
    conditions: list[str] = Field(default_factory=list, max_length=30)
    evidence: str = Field(default='', max_length=2000)
    confirmation: Literal['unconfirmed','reported_confirmed','tentative','disputed'] = 'unconfirmed'
    statement_type: Literal['agreement','promise','request','expectation','proposal','conditional','understanding','disputed'] = 'understanding'

class Record(BaseModel):
    model_config = ConfigDict(extra='forbid')
    start_date: date | None = None
    planned_days: int = Field(default=1,ge=1,le=366)
    timezone: str = Field(default="Asia/Kolkata",max_length=80)
    resources: list[Resource] = Field(default_factory=list,max_length=20)
    person_ids: list[str] = Field(default_factory=list,max_length=30)
    conversation_id: str | None = None
    draft_id: str | None = Field(default=None, max_length=100)
    kind: Kind
    title: str = Field(min_length=2, max_length=300)
    body: str = Field(default='', max_length=12000)
    source: str = Field(default='', max_length=2000)
    status: Literal['active','waiting','completed','archived'] = 'active'
    steps: list[Step] = Field(default_factory=list, max_length=100)
    outcome: str = Field(default='', max_length=1000)
    trigger: str = Field(default='', max_length=300)
    waiting_on: str = Field(default='', max_length=300)
    review_date: date | None = None
    classification: Literal['request','promise','offer','expectation','assumption','delegation','tentative','dependency'] = 'tentative'
    agreement_details: AgreementDetails | None = None
    recipient: str = Field(default='', max_length=320)
    related_id: str | None = None
    daily_minutes: int = Field(default=30, ge=1, le=1440)
    baseline: str = Field(default='', max_length=1000)
    @model_validator(mode='after')
    def valid_schedule(self):
        if any(s.day>self.planned_days for s in self.steps):
            raise ValueError('Task day must fit within the plan duration.')
        return self

    @field_validator('timezone')
    @classmethod
    def valid_timezone(cls,value):
        from zoneinfo import ZoneInfo
        try: ZoneInfo(value)
        except Exception: raise ValueError('Use a valid IANA timezone')
        return value

class Update(Record):
    revision: int = Field(ge=1)
class Preflight(BaseModel):
    available_hours: float = Field(ge=0, le=10000)
    existing_hours: float = Field(ge=0, le=10000)
    proposed_hours: float = Field(gt=0, le=10000)
class Shift(BaseModel):
    days: int = Field(ge=-365, le=365)
    revision: int

def install_workspace(app, db, user, now, audit):
    global _db, _now, _audit
    _db, _now, _audit = db, now, audit
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS workspace_records(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,kind TEXT NOT NULL,title TEXT NOT NULL,payload TEXT NOT NULL,revision INTEGER NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS workspace_owner_kind ON workspace_records(user_id,kind,updated_at);
        CREATE TABLE IF NOT EXISTS workspace_versions(record_id TEXT NOT NULL,user_id TEXT NOT NULL,revision INTEGER NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(record_id,revision));''')
        c.execute('CREATE TABLE IF NOT EXISTS workspace_draft_saves(user_id TEXT NOT NULL,draft_id TEXT NOT NULL,record_id TEXT NOT NULL,PRIMARY KEY(user_id,draft_id))')
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS conversation_messages(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,session_id TEXT NOT NULL,role TEXT NOT NULL,body TEXT NOT NULL,created_at TEXT NOT NULL)")
        c.execute("CREATE INDEX IF NOT EXISTS messages_owner ON conversation_messages(user_id,created_at)")
    @app.get('/api/v1/conversations')
    def conversations(uid: str = Depends(user)):
        with db() as c:
            return [dict(r) for r in c.execute('SELECT * FROM conversation_messages WHERE user_id=? ORDER BY created_at,id',(uid,))]
    @app.get('/api/v1/workspace')
    def listing(q: str = '', uid: str = Depends(user)):
        return search(uid, q)
    @app.post('/api/v1/workspace')
    def create(body: Record, uid: str = Depends(user)):
        return save(uid, body)
    @app.patch('/api/v1/workspace/{rid}')
    def update(rid: str, body: Update, uid: str = Depends(user)):
        return save(uid, Record(**body.model_dump(exclude={'revision'})), rid, body.revision)
    @app.delete('/api/v1/workspace/{rid}')
    def delete(rid: str, uid: str = Depends(user)):
        return remove(uid,rid)
    @app.get('/api/v1/workspace/{rid}/history')
    def history(rid: str, uid: str = Depends(user)):
        with db() as c:
            return [dict(r) | {'payload':json.loads(r['payload'])} for r in c.execute('SELECT revision,payload,created_at FROM workspace_versions WHERE record_id=? AND user_id=? ORDER BY revision DESC',(rid,uid))]
    @app.post('/api/v1/workspace/{rid}/shift')
    def shift(rid: str, body: Shift, uid: str = Depends(user)):
        records = search(uid)
        r = next((r for r in records if r['id']==rid),None)
        if not r: raise HTTPException(404,'Record not found')
        data = Record(**{k:r[k] for k in Record.model_fields})
        if data.start_date:data.start_date += timedelta(days=body.days)
        for step in data.steps:
            if step.due and not step.done: step.due += timedelta(days=body.days)
        if data.review_date: data.review_date += timedelta(days=body.days)
        return save(uid,data,rid,body.revision)
    @app.post('/api/v1/preflight')
    def preflight(body: Preflight, uid: str = Depends(user)):
        remaining=body.available_hours-body.existing_hours-body.proposed_hours
        return {'remaining_hours':round(remaining,2),'fits':remaining>=0,'basis':'Your supplied estimates only; calendar is not connected.','suggestion':'Fits the supplied time budget.' if remaining>=0 else f'Reduce scope or free up {abs(remaining):g} hours before accepting.'}

def search(uid, q=''):
    with _db() as c:
        rows=c.execute("SELECT * FROM workspace_records WHERE user_id=? AND kind NOT IN ('case','note') ORDER BY updated_at DESC",(uid,)).fetchall()
    result=[Record(**json.loads(r['payload'])).model_dump(mode='json') | {k:r[k] for k in ('id','revision','created_at','updated_at')} for r in rows]
    return [r for r in result if q.casefold() in json.dumps(r,ensure_ascii=False).casefold()]

def get(uid, rid):
    with _db() as c:
        row=c.execute('SELECT * FROM workspace_records WHERE id=? AND user_id=?',(rid,uid)).fetchone()
    if not row: return None
    return Record(**json.loads(row['payload'])).model_dump(mode='json') | {k:row[k] for k in ('id','revision','created_at','updated_at')}

def save(uid, body, rid=None, revision=None):
    payload=body.model_dump(mode='json'); stamp=_now(); fresh=rid is None; rid=rid or secrets.token_urlsafe(16)
    with _db() as c:
        c.execute('BEGIN IMMEDIATE')
        if fresh and body.draft_id:
            previous=c.execute('SELECT record_id FROM workspace_draft_saves WHERE user_id=? AND draft_id=?',(uid,body.draft_id)).fetchone()
            if previous:
                existing=c.execute('SELECT * FROM workspace_records WHERE id=? AND user_id=?',(previous['record_id'],uid)).fetchone()
                if existing:
                    return json.loads(existing['payload']) | {k:existing[k] for k in ('id','revision','updated_at')}
                raise HTTPException(409,'This draft was already saved and later removed.')
        for pid in body.person_ids:
            if not c.execute('SELECT 1 FROM people WHERE id=? AND user_id=?',(pid,uid)).fetchone():raise HTTPException(422,'Person not found')
        if body.conversation_id and not c.execute('SELECT 1 FROM conversation_messages WHERE session_id=? AND user_id=? UNION SELECT 1 FROM conversation_sessions WHERE id=? AND user_id=?',(body.conversation_id,uid,body.conversation_id,uid)).fetchone():
            raise HTTPException(422,'Source conversation not found.')
        if body.related_id:
            if body.related_id==rid or not c.execute('SELECT 1 FROM workspace_records WHERE id=? AND user_id=?',(body.related_id,uid)).fetchone(): raise HTTPException(422,'Choose an existing related record.')
        if not fresh:
            row=c.execute('SELECT revision,kind FROM workspace_records WHERE id=? AND user_id=?',(rid,uid)).fetchone()
            if not row: raise HTTPException(404,'Record not found')
            if row['revision']!=revision: raise HTTPException(409,'This record changed. Refresh before saving.')
            if row['kind']!=body.kind: raise HTTPException(422,'Record type cannot change.')
        rev=1 if fresh else revision+1
        raw=json.dumps(payload)
        if fresh: c.execute('INSERT INTO workspace_records VALUES(?,?,?,?,?,?,?,?)',(rid,uid,body.kind,body.title,raw,rev,stamp,stamp))
        else: c.execute('UPDATE workspace_records SET title=?,payload=?,revision=?,updated_at=? WHERE id=? AND user_id=?',(body.title,raw,rev,stamp,rid,uid))
        if fresh and body.draft_id: c.execute('INSERT INTO workspace_draft_saves VALUES(?,?,?)',(uid,body.draft_id,rid))
        c.execute('INSERT INTO workspace_versions VALUES(?,?,?,?,?)',(rid,uid,rev,raw,stamp))
        c.execute("DELETE FROM graph_edges WHERE user_id=? AND source_type='workspace' AND source_id=?",(uid,rid))
        if body.related_id:
            c.execute('INSERT INTO graph_edges VALUES(?,?,?,?,?,?,?,?,?,?)',(secrets.token_urlsafe(14),uid,'workspace',rid,'RELATED_TO','workspace',body.related_id,body.source[:500],'user_confirmed',stamp))
        c.execute("DELETE FROM graph_edges WHERE user_id=? AND source_type='person' AND target_type='workspace' AND target_id=?",(uid,rid))
        for pid in set(body.person_ids):
            c.execute('INSERT OR IGNORE INTO graph_edges VALUES(?,?,?,?,?,?,?,?,?,?)',(secrets.token_urlsafe(14),uid,'person',pid,'RELATED_TO','workspace',rid,body.source[:500],'user_confirmed',stamp))
        _audit(c,uid,'workspace',rid,'created' if fresh else 'updated',{'title':body.title,'kind':body.kind,'revision':rev})
    return payload | {'id':rid,'revision':rev,'updated_at':stamp}


def remove(uid, rid, revision=None):
    with _db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT revision FROM workspace_records WHERE id=? AND user_id=?',(rid,uid)).fetchone()
        if not row: raise HTTPException(404,'Record not found')
        if revision is not None and row['revision']!=revision: raise HTTPException(409,'This record changed. Review it again before deleting.')
        c.execute('DELETE FROM workspace_records WHERE id=? AND user_id=?',(rid,uid))
        c.execute('DELETE FROM workspace_versions WHERE record_id=? AND user_id=?',(rid,uid))
        c.execute("DELETE FROM graph_edges WHERE user_id=? AND ((source_type='workspace' AND source_id=?) OR (target_type='workspace' AND target_id=?))",(uid,rid,rid))
        _audit(c,uid,'workspace',rid,'deleted',{})
    return {'deleted':True}


def store_message(uid, sid, item):
    if getattr(item,'role',None) not in {'user','assistant'} or not getattr(item,'text_content',None): return
    with _db() as c:
        c.execute('INSERT OR IGNORE INTO conversation_messages VALUES(?,?,?,?,?,?)',(sid+item.id,uid,sid,item.role,item.text_content,_now()))
