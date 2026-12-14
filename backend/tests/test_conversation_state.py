import unittest

from agent import VowtrailAgent
from app.closing import ClosingState


class ConversationStateTests(unittest.TestCase):
    def test_correction_keeps_other_pending_topic(self):
        agent = VowtrailAgent.__new__(VowtrailAgent)
        agent.pending = []
        agent.closing = ClosingState()
        agent.change_review = ClosingState()
        agent.stage('workspace', {'version': 1}, 'Interview plan')
        agent.stage('calendar', {'version': 1}, 'Practice session')
        agent.closing.request('first-turn')
        agent.stage('workspace', {'version': 2}, 'interview plan')
        self.assertEqual(len(agent.pending), 2)
        self.assertEqual(agent.pending[0][1]['version'], 2)
        self.assertEqual(agent.pending[1][2], 'Practice session')
        self.assertIsNone(agent.closing.request_turn)
