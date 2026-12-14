import unittest

from google.genai import types
from agent import voice_input_config


class VoiceLatencyTests(unittest.TestCase):
    def test_spoken_turn_ends_after_short_pause(self):
        detection = voice_input_config().automatic_activity_detection
        self.assertEqual(detection.silence_duration_ms, 500)
        self.assertEqual(detection.start_of_speech_sensitivity, types.StartSensitivity.START_SENSITIVITY_HIGH)
        self.assertEqual(detection.end_of_speech_sensitivity, types.EndSensitivity.END_SENSITIVITY_HIGH)
