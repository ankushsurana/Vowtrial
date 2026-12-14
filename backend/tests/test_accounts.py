import hashlib,json,secrets,time,unittest,os
import jwt
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from unittest.mock import patch,AsyncMock
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from tests import test_workflows
from app.main import app,user,db,serializer,COOKIE
from app.auth import hash_password,verify_password,authorized_voice,initialize
from app.workspace import store_message
from app.preferences import remember_preference,preferences
from app.calendar import store_tokens

class AccountTests(unittest.TestCase):
 def setUp(self):
  self.overrides=dict(app.dependency_overrides);app.dependency_overrides.clear()
  with db() as c:c.execute('DELETE FROM login_attempts')
  self.a=TestClient(app);self.b=TestClient(app)
  self.password='Private test password 123!'
  self.email='a-'+secrets.token_hex(5)+'@example.com'
  self.pa=self.a.post('/api/v1/auth/signup',json={'name':'Alice','username':self.email,'password':self.password}).json()
  self.pb=self.b.post('/api/v1/auth/signup',json={'name':'Bob','username':'b-'+secrets.token_hex(5)+'@example.com','password':self.password}).json()
 def tearDown(self):
  app.dependency_overrides.clear();app.dependency_overrides.update(self.overrides)
  self.a.close();self.b.close()
 def test_roles_password_and_duplicate_email(self):
  self.assertEqual(self.pa['role'],'user')
  self.assertNotIn('password_hash',self.pa)
  with db() as c:h=c.execute('SELECT password_hash FROM users WHERE id=?',(self.pa['id'],)).fetchone()[0]
  self.assertNotIn(self.password,h);self.assertTrue(verify_password(self.password,h));self.assertFalse(verify_password('wrong',h))
  r=self.b.post('/api/v1/auth/signup',json={'name':'Other','username':self.email.upper(),'password':self.password})
  self.assertEqual(r.status_code,409)
  r=self.b.post('/api/v1/auth/signup',json={'name':'Other','username':'role@example.com','password':self.password,'role':'admin'})
  self.assertEqual(r.status_code,422)
  self.assertEqual(self.a.get('/api/v1/auth/me').json()['id'],self.pa['id'])
 def test_private_records_and_recall(self):
  goal=self.a.post('/api/v1/workspace',json={'kind':'goal','title':'Alice unique private goal'}).json()
  person=self.a.post('/api/v1/people',json={'display_name':'Private colleague'}).json()
  project=self.a.post('/api/v1/projects',json={'name':'Private project'}).json()
  proposal=self.a.post('/api/v1/actions/commitments/prepare',json={'title':'Alice private promise','source_text':'I will finish the report'}).json()
  self.assertEqual(self.b.post('/api/v1/actions/'+proposal['action_id']+'/confirm').status_code,409)
  self.a.post('/api/v1/actions/'+proposal['action_id']+'/confirm').raise_for_status()
  store_message(self.pa['id'],'private-session',SimpleNamespace(id='private-message',role='user',text_content='Alice confidential conversation'))
  remember_preference(self.pa['id'],'length','I prefer short answers')
  for path in ['workspace','people','projects','commitments','conversations','notifications','relationships']:
   self.assertEqual(self.b.get('/api/v1/'+path).json(),[],path)
  self.assertEqual(self.b.get('/api/v1/recall?q=Alice').json()['matches'],[])
  self.assertEqual(preferences(self.pb['id']),[])
  self.assertEqual(self.b.delete('/api/v1/workspace/'+goal['id']).status_code,404)
  self.assertEqual(self.b.get('/api/v1/recall/goal/'+goal['id']).status_code,404)
  self.assertEqual(self.b.get('/api/v1/workspace/'+goal['id']+'/history').json(),[])
  self.assertEqual(self.b.delete('/api/v1/people/'+person['id']).status_code,404)
  self.assertEqual(self.b.delete('/api/v1/projects/'+project['id']).status_code,404)
  self.assertEqual(self.b.post('/api/v1/workspace',json={'kind':'goal','title':'Bad link','person_ids':[person['id']]}).status_code,422)
 def test_calendar_requires_own_consent(self):
  with patch.dict(os.environ,{'GOOGLE_TOKEN_KEY':Fernet.generate_key().decode()}):
   store_tokens(self.pa['id'],{'access_token':'synthetic','refresh_token':'synthetic','expires_at':time.time()+3600})
   self.assertTrue(self.a.get('/api/v1/calendar/status').json()['connected'])
   self.assertFalse(self.b.get('/api/v1/calendar/status').json()['connected'])
   self.b.delete('/api/v1/calendar/disconnect').raise_for_status()
   self.assertTrue(self.a.get('/api/v1/calendar/status').json()['connected'])
   r=self.b.get('/api/v1/calendar/events',params={'start':'2027-01-01T00:00:00Z','end':'2027-01-02T00:00:00Z'})
   self.assertEqual(r.status_code,409)
 def test_voice_token_dispatches_agent_without_api_round_trip(self):
  with patch.dict(os.environ,{'LIVEKIT_URL':'wss://example.livekit.cloud','LIVEKIT_API_KEY':'test-key','LIVEKIT_API_SECRET':'x'*40,'GOOGLE_API_KEY':'test-model-key'}):
   with patch('app.main.api.LiveKitAPI',side_effect=AssertionError('Session creation must not call LiveKit API')):
    response=self.a.post('/api/v1/voice/sessions')
  self.assertEqual(response.status_code,200,response.text)
  data=response.json()
  claims=jwt.decode(data['token'],options={'verify_signature':False})
  self.assertEqual(claims['sub'],self.pa['id'])
  self.assertEqual(claims['video']['room'],data['session_id'])
  self.assertEqual(claims['roomConfig']['agents'][0]['agentName'],'vowtrail')
  with db() as c:c.execute('DELETE FROM conversation_sessions WHERE id=?',(data['session_id'],))
 def test_revocation_and_account_switch(self):
  old=self.a.cookies.get(COOKIE)
  self.assertEqual(self.a.get('/api/v1/workspace',headers={'X-Vowtrail-Account':self.pb['id']}).status_code,401)
  self.a.post('/api/v1/auth/logout').raise_for_status()
  with TestClient(app) as replay:
   replay.cookies.set(COOKIE,old)
   self.assertEqual(replay.get('/api/v1/workspace').status_code,401)
   replay.cookies.set(COOKIE,serializer.dumps({'uid':'local-demo-user'}))
   self.assertEqual(replay.get('/api/v1/workspace').status_code,401)
 @patch.dict(os.environ, {'LIVEKIT_URL':'wss://voice.example.invalid','LIVEKIT_API_KEY':'synthetic-test-key','LIVEKIT_API_SECRET':'synthetic-test-secret-at-least-32-characters','GOOGLE_API_KEY':'synthetic-google-test-key'})
 def test_voice_bound_to_owner_and_session(self):
  with patch('app.main.api.LiveKitAPI') as provider:
   lk=provider.return_value.__aenter__.return_value
   lk.agent_dispatch.create_dispatch=AsyncMock()
   r=self.a.post('/api/v1/voice/sessions');self.assertEqual(r.status_code,200,r.text)
   sid=r.json()['session_id']
   self.assertTrue(authorized_voice(self.pa['id'],sid));self.assertFalse(authorized_voice(self.pb['id'],sid))
   self.b.delete('/api/v1/voice/sessions/'+sid)
   self.assertTrue(authorized_voice(self.pa['id'],sid))
  with patch('app.main.api.LiveKitAPI'):
   self.a.post('/api/v1/auth/logout').raise_for_status()
  self.assertFalse(authorized_voice(self.pa['id'],sid))
 def test_legacy_migration_is_idempotent(self):
  with db() as c:before=c.execute("SELECT * FROM users WHERE id='local-demo-user'").fetchone()
  if not before:
   with patch.dict(os.environ,{'VOWTRAIL_DEMO_PASSCODE':self.password}):initialize(db)
   with db() as c:before=c.execute("SELECT * FROM users WHERE id='local-demo-user'").fetchone()
  with patch.dict(os.environ,{'VOWTRAIL_DEMO_PASSCODE':'A different bootstrap password'}):initialize(db)
  with db() as c:after=c.execute("SELECT * FROM users WHERE id='local-demo-user'").fetchone()
  self.assertEqual(before['password_hash'],after['password_hash']);self.assertEqual(after['email'],'test123@gmail.com')
