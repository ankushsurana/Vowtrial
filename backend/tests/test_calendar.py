import os,time,unittest
from unittest.mock import patch
from urllib.parse import urlparse,parse_qs
from cryptography.fernet import Fernet
from tests import test_workflows
from fastapi.testclient import TestClient
from app.main import app,db
from app.calendar import EventDraft,prepare,confirm,SCOPES,store_tokens,tokens
from app.relationships import remember_person,remove
from app.workspace import save,Record,search

class CalendarTests(unittest.TestCase):
 def setUp(self):
  self.client=TestClient(app)
  self.env=patch.dict(os.environ,{'GOOGLE_CLIENT_ID':'test-client','GOOGLE_CLIENT_SECRET':'test-secret','GOOGLE_TOKEN_KEY':Fernet.generate_key().decode()})
  self.env.start();self.addCleanup(self.env.stop)
 def draft(self):return EventDraft(title='Study',start='2026-12-20T10:00:00+05:30',end='2026-12-20T11:00:00+05:30')
 def test_validation(self):
  self.assertEqual(self.client.post('/api/v1/calendar/proposals',json={'title':'Bad','start':'2026-12-20T10:00:00','end':'2026-12-20T11:00:00'}).status_code,422)
  self.assertEqual(self.client.get('/api/v1/calendar/events?start=2026-12-20T10:00:00&end=2026-12-20T11:00:00').status_code,422)
 def test_oauth_state_single_use_and_encryption(self):
  url=self.client.post('/api/v1/calendar/connect').json()['url'];params=parse_qs(urlparse(url).query)
  self.assertEqual(params['code_challenge_method'],['S256'])
  data={'access_token':'test-access','refresh_token':'test-refresh','scope':' '.join(SCOPES),'expires_in':3600}
  with patch('app.calendar.oauth_post',return_value=data):
   path='/api/v1/calendar/oauth/callback?state='+params['state'][0]+'&code=synthetic'
   self.assertEqual(self.client.get(path,follow_redirects=False).status_code,303)
   self.assertEqual(self.client.get(path).status_code,400)
  with db() as c:raw=c.execute("SELECT tokens FROM calendar_connections WHERE user_id='test-user'").fetchone()[0]
  self.assertNotIn('test-refresh',raw)
  self.assertEqual(tokens('test-user')['access_token'],'test-access')
  self.assertEqual(self.client.delete('/api/v1/calendar/disconnect').status_code,200)
 def test_confirm_once_and_isolation(self):
  with patch('app.calendar.availability',return_value={'busy':[]}):p=prepare('test-user',self.draft())
  self.assertEqual(self.client.post('/api/v1/calendar/proposals/missing/confirm').status_code,404)
  class Missing:status_code=404
  with patch('app.calendar.availability',return_value={'busy':[]}),patch('app.calendar.tokens',return_value={'access_token':'synthetic'}),patch('app.calendar.httpx.get',return_value=Missing()),patch('app.calendar.google',return_value={'id':'a'+p['id'],'summary':'Study'}) as write:
   self.assertEqual(confirm('test-user',p['id'])['summary'],'Study')
   self.assertEqual(confirm('test-user',p['id'])['summary'],'Study')
   self.assertEqual(write.call_count,1)
  with self.assertRaises(Exception):confirm('another-user',p['id'])
 def test_delete_person_preserves_record(self):
  person=remember_person('delete-user','Test Person',[], 'Explicit person')
  record=save('delete-user',Record(kind='goal',title='Keep this goal',person_ids=[person['person_id']]))
  with self.assertRaises(Exception):remove('other-user','people',person['person_id'])
  remove('delete-user','people',person['person_id'])
  saved=next(r for r in search('delete-user') if r['id']==record['id'])
  self.assertEqual(saved['person_ids'],[])
  self.assertEqual(saved['revision'],2)
