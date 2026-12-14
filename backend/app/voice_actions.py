"""Owner-scoped, reviewable voice edits and deletions."""
import json
from datetime import datetime
from fastapi import HTTPException
from pydantic import ValidationError
from app.workspace import Record, save, remove

WORKSPACE_KINDS = {'goal', 'playbook', 'context', 'agreement', 'draft'}
COMMITMENT_FIELDS = {'title', 'due_at', 'status', 'person_id', 'project_id'}


def prepare(uid, kind, rid, operation, changes=None):
    from app.main import db
    if kind not in WORKSPACE_KINDS | {'commitment'} or operation not in {'edit', 'delete'}:
        raise HTTPException(422, 'Choose a supported record and action.')
    if operation == 'delete' and changes:
        raise HTTPException(422, 'A deletion cannot include edits.')
    with db() as c:
        if kind == 'commitment':
            row = c.execute('SELECT * FROM commitments WHERE id=? AND user_id=?', (rid, uid)).fetchone()
        else:
            row = c.execute('SELECT * FROM workspace_records WHERE id=? AND user_id=? AND kind=?', (rid, uid, kind)).fetchone()
    if not row: raise HTTPException(404, 'Record not found in your account.')
    snapshot = dict(row)
    if operation == 'edit':
        if not changes: raise HTTPException(422, 'Say what should change.')
        if kind == 'commitment':
            if set(changes) - COMMITMENT_FIELDS: raise HTTPException(422, 'Unsupported commitment field.')
            if 'title' in changes and (not isinstance(changes['title'], str) or not changes['title'].strip()):
                raise HTTPException(422, 'Title cannot be empty.')
            if 'due_at' in changes and changes['due_at'] is not None:
                try: due = datetime.fromisoformat(changes['due_at'])
                except (TypeError, ValueError): raise HTTPException(422, 'Use an ISO deadline with a timezone offset.')
                if due.tzinfo is None: raise HTTPException(422, 'Use a deadline with a timezone offset.')
            if 'status' in changes and changes['status'] not in {'open', 'in_progress', 'completed_user_reported'}:
                raise HTTPException(422, 'Unknown commitment status.')
        else:
            if set(changes) - (set(Record.model_fields) - {'kind', 'conversation_id'}):
                raise HTTPException(422, 'Unsupported record field.')
            try: Record.model_validate(json.loads(snapshot['payload']) | changes)
            except ValidationError as exc: raise HTTPException(422, 'The proposed change is invalid.') from exc
    return {'kind':kind, 'record_id':rid, 'operation':operation, 'title':snapshot['title'],
            'changes':changes or {}, 'revision':snapshot.get('revision'),
            'updated_at':snapshot['updated_at']}


def apply(uid, proposal):
    from app.main import db, now, record_activity
    kind, rid, operation = proposal['kind'], proposal['record_id'], proposal['operation']
    if kind != 'commitment':
        if operation == 'delete':
            remove(uid, rid, proposal['revision'])
            return {'verified':True, 'operation':'deleted', 'title':proposal['title']}
        with db() as c:
            row = c.execute('SELECT payload,revision FROM workspace_records WHERE id=? AND user_id=? AND kind=?', (rid, uid, kind)).fetchone()
        if not row: raise HTTPException(404, 'Record not found.')
        if row['revision'] != proposal['revision']: raise HTTPException(409, 'Record changed. Review the edit again.')
        record = Record.model_validate(json.loads(row['payload']) | proposal['changes'])
        result = save(uid, record, rid, proposal['revision'])
        return {'verified':True, 'operation':'updated', 'title':result['title'], 'revision':result['revision']}
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM commitments WHERE id=? AND user_id=?', (rid, uid)).fetchone()
        if not row: raise HTTPException(404, 'Commitment not found.')
        if row['updated_at'] != proposal['updated_at']:
            raise HTTPException(409, 'Commitment changed. Review the edit again.')
        if operation == 'delete':
            c.execute("DELETE FROM graph_edges WHERE user_id=? AND ((source_type='commitment' AND source_id=?) OR (target_type='commitment' AND target_id=?))", (uid,rid,rid))
            c.execute('DELETE FROM commitments WHERE id=? AND user_id=?', (rid,uid))
            record_activity(c,uid,'commitment',rid,'deleted',{'title':row['title']})
            return {'verified':True,'operation':'deleted','title':row['title']}
        changes = proposal['changes']
        for field, table in (('person_id','people'),('project_id','projects')):
            if changes.get(field) and not c.execute(f'SELECT 1 FROM {table} WHERE id=? AND user_id=?',(changes[field],uid)).fetchone():
                raise HTTPException(422, 'Linked person or project not found.')
        fields = list(changes)
        c.execute('UPDATE commitments SET '+','.join(f'{field}=?' for field in fields)+',updated_at=? WHERE id=? AND user_id=?',
                  [changes[field] for field in fields]+[now(),rid,uid])
        for field, relation, target in (('person_id','PROMISED_TO','person'),('project_id','RELATED_TO','project')):
            if field in changes:
                c.execute("DELETE FROM graph_edges WHERE user_id=? AND source_type='commitment' AND source_id=? AND relation=?",(uid,rid,relation))
                if changes[field]:
                    import secrets
                    c.execute('INSERT INTO graph_edges VALUES(?,?,?,?,?,?,?,?,?,?)',
                              (secrets.token_urlsafe(14),uid,'commitment',rid,relation,target,changes[field],row['source_text'][:500],'user_confirmed',now()))
        record_activity(c,uid,'commitment',rid,'updated',{'title':changes.get('title',row['title']),'fields':fields})
        return {'verified':True,'operation':'updated','title':changes.get('title',row['title'])}
