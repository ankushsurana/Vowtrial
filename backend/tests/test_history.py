import unittest
from types import SimpleNamespace
from fastapi.testclient import TestClient
from tests import test_workflows
app=test_workflows.app
from app.workspace import store_message,Resource
from pydantic import ValidationError
class HistoryTests(unittest.TestCase):
 def setUp(self): self.client=TestClient(app)
 def test_history_owner_and_readonly(self):
  store_message('test-user','history-test',SimpleNamespace(id='1',role='user',text_content='Build a roadmap'))
  store_message('other','private-test',SimpleNamespace(id='2',role='user',text_content='Private'))
  messages=self.client.get('/api/v1/conversations').json()
  self.assertTrue(any(m['session_id']=='history-test' for m in messages))
  self.assertFalse(any(m['session_id']=='private-test' for m in messages))
  self.assertEqual(self.client.post('/api/v1/conversations',json={}).status_code,405)
 def test_resource_and_source_validation(self):
  for url in ['javascript:alert(1)','https://','https://user:password@example.com']:
   with self.assertRaises(ValidationError):Resource(title='Bad',url=url)
  self.assertEqual(self.client.post('/api/v1/workspace',json={'kind':'goal','title':'Roadmap','conversation_id':'someone-elses-session'}).status_code,422)
