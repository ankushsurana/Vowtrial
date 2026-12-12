import unittest
from types import SimpleNamespace
from datetime import datetime,timedelta,timezone
from tests import test_workflows
from app.workspace import Record,save,store_message
from app.recall import retrieve,read
from app.main import db
from worker import run_once
class RecallTests(unittest.TestCase):
 def test_natural_query_and_full_details(self):
  r=save('test-user',Record(kind='goal',title='Python mastery',body='Learn functions',steps=[{'title':'Build calculator'}]))
  found=retrieve('test-user','What goals do I have about Python?')
  self.assertTrue(any(m['id']==r['id'] for m in found['matches']))
  self.assertEqual(read('test-user','goal',r['id'])['record']['steps'][0]['title'],'Build calculator')
 def test_conversation_and_isolation(self):
  store_message('test-user','recall-session',SimpleNamespace(id='message',role='user',text_content='Discussed Jaipur travel with Anita'))
  self.assertTrue(retrieve('test-user','What did we discuss about Jaipur?')['matches'])
  self.assertFalse(retrieve('different-user','Jaipur')['matches'])
 def test_notifications_idempotent(self):
  tomorrow=(datetime.now(timezone.utc)+timedelta(hours=1))
  r=save('reminder-user',Record(kind='goal',title='Deadline test',start_date=tomorrow.date(),timezone='UTC',steps=[{'title':'Submit task','at':tomorrow.time().replace(tzinfo=None)}]))
  run_once();run_once()
  with db() as c:
   count=c.execute("SELECT count(*) FROM notifications WHERE user_id='reminder-user'").fetchone()[0]
  self.assertEqual(count,1)

 def test_index_tracks_changes_and_nonmessage_events(self):
  r=save('index-user',Record(kind='goal',title='Zephyr original'))
  self.assertTrue(retrieve('index-user','Zephyr')['matches'])
  save('index-user',Record(kind='goal',title='Updated Quartz'),r['id'],1)
  self.assertFalse(retrieve('index-user','Zephyr')['matches'])
  self.assertTrue(retrieve('index-user','Quartz')['matches'])
  with db() as c:c.execute('DELETE FROM workspace_records WHERE id=?',(r['id'],))
  self.assertFalse(retrieve('index-user','Quartz')['matches'])
  store_message('index-user','session',SimpleNamespace(id='handoff'))
