import unittest
from unittest.mock import patch

from google.genai import live
from app.voice_network import enable_gemini_address_fallback


class VoiceNetworkTests(unittest.TestCase):
    def test_gemini_connect_uses_fast_address_fallback(self):
        calls=[]
        def fake_connect(uri,*args,**kwargs):
            calls.append((uri,kwargs))
            return object()
        with patch.object(live,'ws_connect',fake_connect):
            enable_gemini_address_fallback()
            first=live.ws_connect
            enable_gemini_address_fallback()
            self.assertIs(live.ws_connect,first)
            live.ws_connect('wss://example.test')
        self.assertEqual(calls[0][1]['happy_eyeballs_delay'],0.25)


if __name__=='__main__': unittest.main()
