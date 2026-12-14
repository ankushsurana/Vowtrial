"""Real LiveKit and Gemini greeting check using a disposable account."""
import asyncio
import os
import secrets
import time
import wave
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
    reply=asyncio.Event()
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
                        elif segment.final:
                            reply.set()
            await room.connect(response.json()['server_url'],response.json()['token'])
            await asyncio.wait_for(greeting.wait(),40)
            print('Gemini Live connected and the agent greeted the test user.',flush=True)
            started=time.perf_counter()
            if os.getenv('VOWTRAIL_SMOKE_WAV'):
                with wave.open(os.environ['VOWTRAIL_SMOKE_WAV'],'rb') as wav:
                    assert wav.getnchannels()==1 and wav.getsampwidth()==2
                    source=rtc.AudioSource(wav.getframerate(),1)
                    track=rtc.LocalAudioTrack.create_audio_track('test-microphone',source)
                    await room.local_participant.publish_track(track,rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
                    samples=wav.getframerate()//50
                    while chunk:=wav.readframes(samples):
                        if len(chunk)<samples*2: chunk+=bytes(samples*2-len(chunk))
                        await source.capture_frame(rtc.AudioFrame(data=chunk,sample_rate=wav.getframerate(),num_channels=1,samples_per_channel=samples))
                        await asyncio.sleep(0.02)
                    await asyncio.sleep(0.8)
            else:
                await room.local_participant.send_text('What is two plus two?',topic='lk.chat')
            await asyncio.wait_for(reply.wait(),20)
            print(f'First reply latency after input: {time.perf_counter()-started:.2f}s',flush=True)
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
