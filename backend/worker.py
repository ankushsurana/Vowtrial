"""Durable in-app deadline and record-change notifications."""
import json,secrets,time,logging
from datetime import datetime,timedelta,timezone,date,time as daytime
from zoneinfo import ZoneInfo
from app.main import db

def run_once():
 instant=datetime.now(timezone.utc);sent=0
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS notification_deliveries(key TEXT PRIMARY KEY,created_at TEXT NOT NULL)')
  c.execute('BEGIN IMMEDIATE')
  def notify(uid,key,body,cid=None):
   nonlocal sent
   if c.execute('INSERT OR IGNORE INTO notification_deliveries VALUES(?,?)',(key,instant.isoformat())).rowcount:
    c.execute('INSERT INTO notifications VALUES(?,?,?,?,?,NULL)',(secrets.token_urlsafe(14),uid,cid,body,instant.isoformat()));sent+=1
  def deadline(uid,key,title,value,cid=None):
   if value.tzinfo is None:value=value.replace(tzinfo=timezone.utc)
   if value<=instant+timedelta(hours=24):
    state='overdue' if value<instant else 'due within 24 hours'
    notify(uid,f'{uid}:{key}:{value.isoformat()}:{state}',f'{title} — {state}. Deadline: {value.isoformat()}',cid)
  for r in c.execute("SELECT * FROM commitments WHERE status IN ('open','in_progress') AND due_at IS NOT NULL").fetchall():
   deadline(r['user_id'],'commitment:'+r['id'],r['title'],datetime.fromisoformat(r['due_at']),r['id'])
  for r in c.execute('SELECT * FROM workspace_records').fetchall():
   p=json.loads(r['payload'])
   if p.get('status') in {'completed','archived'}:continue
   tz=ZoneInfo(p.get('timezone','Asia/Kolkata'))
   if p.get('review_date'):deadline(r['user_id'],'review:'+r['id'],p['title']+' review',datetime.combine(date.fromisoformat(p['review_date']),daytime(9),tz))
   for i,s in enumerate(p.get('steps',[])):
    if s.get('done'):continue
    day=date.fromisoformat(s['due']) if s.get('due') else date.fromisoformat(p['start_date'])+timedelta(days=s.get('day',1)-1) if p.get('start_date') else None
    if day:deadline(r['user_id'],f"task:{r['id']}:{i}",p['title']+': '+s['title'],datetime.combine(day,daytime.fromisoformat(s['at']) if s.get('at') else daytime(9),tz))
  for r in c.execute("SELECT * FROM activity_logs WHERE action IN ('updated','corrected','completed_user_reported','deleted')").fetchall():
   d=json.loads(r['details_json']);notify(r['user_id'],'change:'+r['id'],f"{d.get('title') or d.get('name') or r['entity_type']}: {r['action'].replace('_',' ')}.")
 return sent
if __name__=='__main__':
 while True:
  try:run_once()
  except Exception:logging.exception('Reminder cycle failed; retrying next minute')
  time.sleep(60)
