"""Real LiveKit and Gemini greeting check using a disposable account."""
import asyncio
import os
import secrets
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv
from livekit import rtc

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
load_dotenv(Path(__file__).resolve().parents[2]/'.env')


async def main():
    email='voice-connect-'+secrets.token_hex(7)+'@example.invalid'
    password=secrets.token_urlsafe(25)
    room=rtc.Room()
    greeting=asyncio.Event()
    uid=None
    async with httpx.AsyncClient(base_url='http://127.0.0.1:8000',timeout=30) as client:
        try:
            response=await client.post('/api/v1/auth/signup',json={'name':'Disposable voice test','username':email,'password':password})
            response.raise_for_status()
            uid=response.json()['id']
            response=await client.post('/api/v1/voice/sessions')
            response.raise_for_status()
            @room.on('transcription_received')
            def transcribed(segments,participant,publication):
                if participant.identity!=room.local_participant.identity:
                    for segment in segments:
                        if segment.final and 'welcome to vowtrail' in segment.text.casefold():
                            greeting.set()
            await room.connect(response.json()['server_url'],response.json()['token'])
            await asyncio.wait_for(greeting.wait(),40)
            print('Gemini Live connected and the agent greeted the test user.',flush=True)
        finally:
            await room.disconnect()
            if uid:
                from app.main import db
                with db() as c:
                    c.execute('DELETE FROM workspace_draft_saves WHERE user_id=?',(uid,))
                    for table in ['graph_edges','workspace_versions','workspace_records','conversation_messages','conversation_sessions','pending_actions','reminder_jobs','notifications','activity_logs','commitments','people','projects','calendar_proposals','calendar_oauth','calendar_connections','auth_sessions']:
                        c.execute(f'DELETE FROM {table} WHERE user_id=?',(uid,))
                    c.execute('DELETE FROM users WHERE id=? AND email=?',(uid,email))


if __name__=='__main__': asyncio.run(main())
