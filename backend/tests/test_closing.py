import unittest
from app.closing import ClosingState,affirmative
class ClosingTests(unittest.TestCase):
 def test_confirmation_is_a_separate_turn(self):
  state=ClosingState();self.assertFalse(state.confirm('a','yes'));state.request('a')
  self.assertFalse(state.confirm('a','yes'));self.assertFalse(state.confirm('b','thanks'))
  self.assertFalse(state.confirm('b','yes but change the deadline'));self.assertTrue(state.confirm('b','Yes, please.'))
  self.assertFalse(state.playback('thinking','listening'))
  self.assertFalse(state.playback('thinking','speaking'));self.assertTrue(state.playback('speaking','listening'))
  self.assertFalse(state.playback('speaking','listening'))
 def test_negative_or_ambiguous(self):
  for text in ['no','not yet','thank you','yes but wait','do not save','yes please delete everything']:
   self.assertFalse(affirmative(text))
