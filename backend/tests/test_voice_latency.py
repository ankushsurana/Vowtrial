import unittest
import os
from unittest.mock import patch

from google.genai import types
from agent import voice_input_config, voice_model


class VoiceLatencyTests(unittest.TestCase):
    def test_livekit_inference_is_selectable(self):
        with patch.dict(os.environ, {'VOWTRAIL_VOICE_PROVIDER':'livekit','GEMINI_LIVE_MODEL':'gemini-3.8-live'}):
            with patch('agent.inference.RealtimeModel') as livekit, patch('agent.google.realtime.RealtimeModel') as direct:
                voice_model()
        self.assertEqual(livekit.call_args.kwargs['model'], 'google/gemini-3.8-live')
        direct.assert_not_called()

    def test_direct_google_uses_selected_model(self):
        with patch.dict(os.environ, {'VOWTRAIL_VOICE_PROVIDER':'google','GEMINI_LIVE_MODEL':'google/gemini-4-live'}):
            with patch('agent.google.realtime.RealtimeModel') as direct:
                voice_model()
        self.assertEqual(direct.call_args.kwargs['model'], 'gemini-4-live')

    def test_spoken_turn_ends_after_short_pause(self):
        detection = voice_input_config().automatic_activity_detection
        self.assertEqual(detection.silence_duration_ms, 500)
        self.assertEqual(detection.start_of_speech_sensitivity, types.StartSensitivity.START_SENSITIVITY_HIGH)
        self.assertEqual(detection.end_of_speech_sensitivity, types.EndSensitivity.END_SENSITIVITY_HIGH)
