import unittest
from tests import test_workflows
from fastapi.testclient import TestClient
from app.relationships import remember_person
class RelationshipTests(unittest.TestCase):
 def test_person_reused_across_projects(self):
  a=remember_person('test-user','Anita',['Project One'],'Anita works on Project One')
  b=remember_person('test-user','Anita',['Project Two'],'Anita also works on Project Two')
  self.assertEqual(a['person_id'],b['person_id'])
  c=TestClient(test_workflows.app)
  links=c.get('/api/v1/relationships').json()
  self.assertEqual(len([l for l in links if l['source_id']==a['person_id']]),2)
  self.assertEqual(c.patch('/api/v1/people/'+a['person_id'],json={'name':'Anita Sharma'}).status_code,200)
  self.assertEqual(c.post('/api/v1/relationships',json={'person_id':a['person_id'],'target_type':'project','target_id':'missing'}).status_code,404)
