from pydantic import BaseModel,Field
from fastapi import Depends,HTTPException
from typing import Literal
import secrets,json
class Entity(BaseModel):
 name:str=Field(min_length=1,max_length=120)
class Link(BaseModel):
 person_id:str
 target_type:Literal['project','commitment','workspace']
 target_id:str

def install(app,db,user,now,audit,edge):
 global _db,_now,_audit,_edge
 _db,_now,_audit,_edge=db,now,audit,edge
 @app.patch('/api/v1/people/{pid}')
 def edit_person(pid:str,body:Entity,uid:str=Depends(user)):
  return edit(uid,'people','display_name',pid,body.name)
 @app.patch('/api/v1/projects/{pid}')
 def edit_project(pid:str,body:Entity,uid:str=Depends(user)):
  return edit(uid,'projects','name',pid,body.name)
 @app.delete('/api/v1/people/{pid}')
 def delete_person(pid:str,uid:str=Depends(user)):
  return remove(uid,'people',pid)
 @app.delete('/api/v1/projects/{pid}')
 def delete_project(pid:str,uid:str=Depends(user)):
  return remove(uid,'projects',pid)
 @app.get('/api/v1/relationships')
 def links(uid:str=Depends(user)):
  with db() as c:return [dict(r) for r in c.execute("SELECT * FROM graph_edges WHERE user_id=? AND source_type='person'",(uid,))]
 @app.post('/api/v1/relationships')
 def link(body:Link,uid:str=Depends(user)):
  with db() as c:
   table={'project':'projects','commitment':'commitments','workspace':'workspace_records'}[body.target_type]
   if not c.execute('SELECT 1 FROM people WHERE id=? AND user_id=?',(body.person_id,uid)).fetchone() or not c.execute(f'SELECT 1 FROM {table} WHERE id=? AND user_id=?',(body.target_id,uid)).fetchone():raise HTTPException(404,'Related record not found')
   edge(c,uid,'person',body.person_id,'RELATED_TO',body.target_type,body.target_id,'User supplied relationship')
  return {'linked':True}

def edit(uid,table,column,pid,name):
 with _db() as c:
  if not name.strip():raise HTTPException(422,'Name is required')
  if not c.execute(f'UPDATE {table} SET {column}=? WHERE id=? AND user_id=?',(name.strip(),pid,uid)).rowcount:raise HTTPException(404,'Record not found')
  _audit(c,uid,table,pid,'updated',{'name':name.strip()})
 return {'id':pid}

def remember_person(uid,name,projects,source):
 name=name.strip()
 if not name or len(name)>120:raise ValueError('Invalid name')
 with _db() as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute('SELECT id FROM people WHERE user_id=? AND lower(display_name)=lower(?)',(uid,name)).fetchone()
  pid=row['id'] if row else secrets.token_urlsafe(14)
  if not row:
   c.execute('INSERT INTO people VALUES(?,?,?,?,?,?)',(pid,uid,name,'[]',None,_now()))
   _audit(c,uid,'person',pid,'identified_in_conversation',{'name':name,'source':source})
  for title in projects:
   title=title.strip()
   if not title or len(title)>120:continue
   row=c.execute('SELECT id FROM projects WHERE user_id=? AND lower(name)=lower(?)',(uid,title)).fetchone()
   project=row['id'] if row else secrets.token_urlsafe(14)
   if not row:c.execute('INSERT INTO projects VALUES(?,?,?,?,?)',(project,uid,title,'active',_now()))
   _edge(c,uid,'person',pid,'RELATED_TO','project',project,source)
 return {'person_id':pid,'name':name}


def remove(uid,table,pid):
 kind='person' if table=='people' else 'project'
 with _db() as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute(f'SELECT * FROM {table} WHERE id=? AND user_id=?',(pid,uid)).fetchone()
  if not row:raise HTTPException(404,'Record not found')
  if table=='people':
   for r in c.execute('SELECT * FROM workspace_records WHERE user_id=?',(uid,)).fetchall():
    payload=json.loads(r['payload'])
    if pid not in payload.get('person_ids',[]):continue
    payload['person_ids']=[x for x in payload['person_ids'] if x!=pid]
    raw=json.dumps(payload);revision=r['revision']+1;stamp=_now()
    c.execute('UPDATE workspace_records SET payload=?,revision=?,updated_at=? WHERE id=?',(raw,revision,stamp,r['id']))
    c.execute('INSERT INTO workspace_versions VALUES(?,?,?,?,?)',(r['id'],uid,revision,raw,stamp))
  c.execute('DELETE FROM graph_edges WHERE user_id=? AND ((source_type=? AND source_id=?) OR (target_type=? AND target_id=?))',(uid,kind,pid,kind,pid))
  c.execute(f'DELETE FROM {table} WHERE id=? AND user_id=?',(pid,uid))
  _audit(c,uid,kind,pid,'deleted',{'name':row['display_name'] if kind=='person' else row['name']})
 return {'deleted':True}
