"""Inspectable conversation preferences, stored using existing versioned records."""
import json
from app.workspace import Record, save
from app.voice_intent import explicit_preference

TRIGGER = 'Assistant preference'


def preferences(uid):
    from app.main import db
    with db() as c:
        rows = c.execute("SELECT payload FROM workspace_records WHERE user_id=? AND kind='context' ORDER BY updated_at DESC", (uid,)).fetchall()
    result = []
    for row in rows:
        p = json.loads(row['payload'])
        if p.get('trigger') == TRIGGER and p.get('status') == 'active':
            result.append({'topic': p['title'], 'preference': p['body'][:500]})
            if len(result) == 12:
                break
    return result


def remember_preference(uid, topic, source, conversation_id=None):
    from app.main import db
    if not explicit_preference(source):
        raise ValueError('Ask the user to explicitly state a preference first.')
    title = 'Preference: ' + topic.strip()[:100]
    with db() as c:
        rows = c.execute("SELECT id,revision,payload FROM workspace_records WHERE user_id=? AND kind='context' AND title=? ORDER BY updated_at DESC", (uid,title)).fetchall()
    previous = next((r for r in rows if json.loads(r['payload']).get('trigger') == TRIGGER), None)
    record = Record(kind='context', title=title, body=source[:2000], source=source[:2000], trigger=TRIGGER, conversation_id=conversation_id)
    return save(uid, record, previous['id'], previous['revision']) if previous else save(uid, record)
