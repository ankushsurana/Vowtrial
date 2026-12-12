import os,tempfile,unittest
from pathlib import Path
os.environ['VOWTRAIL_DB_PATH']=str(Path(tempfile.mkdtemp())/'test.db')
from fastapi.testclient import TestClient
from app.main import app,user
from app.workspace import Record,save,search
app.dependency_overrides[user]=lambda:'test-user'
class Workflows(unittest.TestCase):
 def setUp(self): self.client=TestClient(app)
 def test_lifecycle_and_conflict(self):
  r=self.client.post('/api/v1/workspace',json={'kind':'goal','title':'Learn Python','steps':[{'title':'Build a script','due':'2026-12-15'}]}).json()
  self.assertEqual(r['revision'],1)
  shifted=self.client.post('/api/v1/workspace/'+r['id']+'/shift',json={'days':7,'revision':1})
  self.assertEqual(shifted.json()['steps'][0]['due'],'2026-12-22')
  self.assertEqual(self.client.post('/api/v1/workspace/'+r['id']+'/shift',json={'days':7,'revision':1}).status_code,409)
  self.assertEqual(len(self.client.get('/api/v1/workspace/'+r['id']+'/history').json()),2)
  self.assertEqual(self.client.delete('/api/v1/workspace/'+r['id']).status_code,200)
  self.assertEqual(self.client.get('/api/v1/workspace/'+r['id']+'/history').json(),[])
 def test_ownership(self):
  r=save('someone-else',Record(kind='context',title='Private note'))
  self.assertFalse(any(x['id']==r['id'] for x in self.client.get('/api/v1/workspace').json()))
  self.assertEqual(self.client.delete('/api/v1/workspace/'+r['id']).status_code,404)
  self.assertEqual(self.client.post('/api/v1/workspace',json={'kind':'goal','title':'Bad link','related_id':r['id']}).status_code,422)
 def test_commitment_confirmation(self):
  p=self.client.post('/api/v1/actions/commitments/prepare',json={'title':'Send report','source_text':'I will send the report'}).json()
  url='/api/v1/actions/'+p['action_id']+'/confirm'
  self.assertEqual(self.client.post(url).status_code,200)
  self.assertEqual(self.client.post(url).status_code,409)
  self.assertEqual(self.client.post('/api/v1/actions/commitments/prepare',json={'title':'Send report','source_text':'Maybe I might send it'}).status_code,422)
 def test_budget_and_validation(self):
  self.assertFalse(self.client.post('/api/v1/preflight',json={'available_hours':10,'existing_hours':8,'proposed_hours':5}).json()['fits'])
  self.assertEqual(self.client.post('/api/v1/workspace',json={'kind':'draft','title':'Message','status':'sent'}).status_code,422)
if __name__=='__main__': unittest.main()
