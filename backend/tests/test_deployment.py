import unittest
from unittest.mock import patch
from tests import test_workflows
from app.main import app,db
from fastapi.testclient import TestClient

class DeploymentTests(unittest.TestCase):
 def setUp(self):
  self.client=TestClient(app)
  with db() as c:c.execute('DELETE FROM login_attempts')
 def tearDown(self):
  with db() as c:c.execute('DELETE FROM login_attempts')
 def test_browser_origin_guard(self):
  r=self.client.post('/api/v1/auth/login',json={'passcode':'wrong'},headers={'Origin':'https://attacker.invalid'})
  self.assertEqual(r.status_code,403)
 def test_failed_signins_are_limited(self):
  with patch.dict('os.environ',{'VOWTRAIL_DEMO_PASSCODE':'test-private-password'}):
   for _ in range(10):self.assertEqual(self.client.post('/api/v1/auth/login',json={'passcode':'wrong'}).status_code,401)
   self.assertEqual(self.client.post('/api/v1/auth/login',json={'passcode':'wrong'}).status_code,429)
 def test_success_clears_throttle_and_headers(self):
  with patch.dict('os.environ',{'VOWTRAIL_DEMO_PASSCODE':'test-private-password'}):
   self.client.post('/api/v1/auth/login',json={'passcode':'wrong'})
   r=self.client.post('/api/v1/auth/login',json={'passcode':'test-private-password'})
   self.assertEqual(r.status_code,200)
   self.assertEqual(r.headers['cache-control'],'no-store')
   self.assertEqual(r.headers['x-content-type-options'],'nosniff')
   with db() as c:self.assertEqual(c.execute('SELECT count(*) FROM login_attempts').fetchone()[0],0)
