"""Fast address-family fallback for Gemini Live WebSocket connections."""
from functools import wraps


def enable_gemini_address_fallback():
    # Google GenAI calls this alias for each Live WebSocket connection. Python's
    # default Windows connect can wait on unreachable IPv6 addresses before IPv4.
    from google.genai import live

    current = live.ws_connect
    if getattr(current, '_vowtrail_address_fallback', False):
        return

    @wraps(current)
    def connect(uri, *args, **kwargs):
        kwargs.setdefault('happy_eyeballs_delay', 0.25)
        return current(uri, *args, **kwargs)

    connect._vowtrail_address_fallback = True
    live.ws_connect = connect
