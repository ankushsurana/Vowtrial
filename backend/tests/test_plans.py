import unittest
from tests import test_workflows
from fastapi.testclient import TestClient
from app.workspace import Record
from pydantic import ValidationError
class PlanTests(unittest.TestCase):
 def test_schedule_roundtrip(self):
  client=TestClient(test_workflows.app)
  payload={'kind':'goal','title':'Two day plan','start_date':'2026-12-15','planned_days':2,'outcome':'Build a working script','steps':[{'title':'Learn variables','day':1,'at':'09:30','minutes':45},{'title':'Write script','day':2,'at':'10:00','minutes':60}],'resources':[{'title':'Python tutorial','url':'https://docs.python.org/3/tutorial/'}]}
  response=client.post('/api/v1/workspace',json=payload)
  self.assertEqual(response.status_code,200)
  record=response.json()
  self.assertEqual(record['steps'][1]['at'],'10:00:00')
  shifted=client.post('/api/v1/workspace/'+record['id']+'/shift',json={'days':7,'revision':1}).json()
  self.assertEqual(shifted['start_date'],'2026-12-22')
  self.assertEqual(shifted['resources'],payload['resources'])
 def test_out_of_range_day(self):
  with self.assertRaises(ValidationError):Record(kind='playbook',title='Invalid plan',planned_days=2,steps=[{'title':'Task','day':3}])
