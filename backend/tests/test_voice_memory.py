import unittest
from tests import test_workflows
from app.voice_intent import is_information_request, explicit_preference
from app.preferences import remember_preference, preferences
from app.main import db

class VoiceMemoryTests(unittest.TestCase):
    def test_status_is_read_only(self):
        for text in ['What are my pending tasks?', 'What remains in my plan?', 'Show my draft', 'Tell me my schedule', 'How do I create a goal?', 'Tell me my remaining commitments', 'Show goals for Anita', 'What did I save yesterday?', "Don't save anything, list my tasks", 'Give me information about outstanding drafts']:
            self.assertTrue(is_information_request(text), text)
        for text in ['Create a goal to learn Python', 'Add a task and show it to me', 'I promised Anita I would call', 'Prepare a new context reminder. Show a review card; do not save anything.', 'Please delete my old goal and show the result']:
            self.assertFalse(is_information_request(text), text)

    def test_preference_updates_and_owner_isolation(self):
        first = remember_preference('preference-user', 'response length', 'I prefer short replies')
        second = remember_preference('preference-user', 'response length', 'Actually I prefer detailed replies')
        self.assertEqual(first['id'], second['id'])
        self.assertEqual(len(preferences('preference-user')), 1)
        self.assertIn('detailed', preferences('preference-user')[0]['preference'])
        self.assertEqual(preferences('other-preference-user'), [])
        with db() as c:
            c.execute('DELETE FROM workspace_records WHERE id=?', (first['id'],))
        self.assertEqual(preferences('preference-user'), [])

    def test_status_never_learns(self):
        text = 'What are my pending tasks? I prefer short replies'
        self.assertFalse(explicit_preference(text))
        with self.assertRaises(ValueError):
            remember_preference('preference-user', 'response length', text)
