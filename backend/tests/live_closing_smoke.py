"""End-to-end live confirmation flow; does not create personal records."""
import asyncio,json,os
from pathlib import Path
import httpx
from dotenv import load_dotenv
from livekit import rtc
load_dotenv(Path(__file__).resolve().parents[2]/'.env')
async def main():
 room=rtc.Room(); ended=asyncio.Event(); response=asyncio.Event(); lines=[]
 @room.on('transcription_received')
 def transcribed(segments,participant,publication):
  if participant.identity!=room.local_participant.identity:
   for segment in segments:
    if segment.final: lines.append(segment.text);response.set()
 @room.on('data_received')
 def data(packet):
  if packet.topic=='vowtrail.action' and json.loads(packet.data).get('type')=='session_finished': ended.set()
 async def send(text):
  response.clear();await room.local_participant.send_text(text,topic='lk.chat');await asyncio.wait_for(response.wait(),35)
 async with httpx.AsyncClient(base_url='http://127.0.0.1:8000',timeout=30) as client:
  (await client.post('/api/v1/auth/login',json={'username':os.getenv('VOWTRAIL_TEST_EMAIL','test123@gmail.com'),'password':os.getenv('VOWTRAIL_TEST_PASSWORD') or os.environ['VOWTRAIL_DEMO_PASSCODE']})).raise_for_status()
  r=await client.post('/api/v1/voice/sessions');r.raise_for_status();c=r.json()
  try:
   await room.connect(c['server_url'],c['token']);await asyncio.wait_for(response.wait(),35)
   await send("Thank you, that's it. I want to end this conversation.")
   assert not ended.is_set(),'Closed before confirmation'
   print('confirmation_requested:',lines[-1],flush=True)
   await send('No, keep talking. What can you help me with?')
   assert not ended.is_set(),'Closed after declining'
   await send("Thanks, that is all. End our conversation.")
   assert not ended.is_set(),'Closed before second confirmation'
   await send('Yes, please.')
   await asyncio.wait_for(ended.wait(),25)
   print('confirmed_closing_received: true',flush=True)
  finally:
   await room.disconnect();await client.delete('/api/v1/voice/sessions/'+c['session_id'])
asyncio.run(main())
