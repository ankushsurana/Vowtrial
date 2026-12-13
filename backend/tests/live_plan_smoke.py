"""Live smoke check: dispatch a test room, receive actual agent audio, clean up."""
import asyncio,os,time,json,secrets
import httpx
from dotenv import load_dotenv
from livekit import rtc
from pathlib import Path
load_dotenv(Path(__file__).resolve().parents[2]/'.env')
async def main():
 room=rtc.Room(); got=asyncio.Event(); proposed=asyncio.Event(); ended=asyncio.Event(); tasks=[]; title="Voice-test-"+secrets.token_hex(6); start=time.perf_counter()
 async def consume(track):
  stream=rtc.AudioStream(track)
  try:
   async for event in stream:
    if any(event.frame.data):
     print(json.dumps({'audio_received':True,'first_audio_ms':round((time.perf_counter()-start)*1000),'sample_rate':event.frame.sample_rate}));got.set();break
  finally: await stream.aclose()
 @room.on('data_received')
 def data(packet):
  if packet.topic=='vowtrail.action':
   m=json.loads(packet.data)
   if m.get('type')=='session_finished': ended.set()
   if m.get('action',{}).get('workspace',{}).get('kind')=='goal':
    print(json.dumps({'review_proposal_received':True,'persisted':False}));proposed.set()
 @room.on('track_subscribed')
 def subscribed(track,publication,participant):
  if track.kind==rtc.TrackKind.KIND_AUDIO: tasks.append(asyncio.create_task(consume(track)))
 async with httpx.AsyncClient(base_url='http://127.0.0.1:8000',timeout=30) as client:
  response=await client.post('/api/v1/auth/login',json={'username':os.getenv('VOWTRAIL_TEST_EMAIL','test123@gmail.com'),'password':os.getenv('VOWTRAIL_TEST_PASSWORD') or os.environ['VOWTRAIL_DEMO_PASSCODE']});response.raise_for_status()
  response=await client.post('/api/v1/voice/sessions');response.raise_for_status();creds=response.json()
  try:
   await room.connect(creds['server_url'],creds['token'])
   await asyncio.wait_for(got.wait(),40)
   await room.local_participant.send_text(f'Prepare a 2-day Python goal roadmap titled {title}. Start 2026-12-20 at 09:30 each day in Asia/Kolkata. I am a beginner, 30 minutes daily. End goal: write a working calculator script. Include https://docs.python.org/3/tutorial/ as a resource, and one concrete task each day. Prepare the complete review card now; these are all the details.',topic='lk.chat')
   await asyncio.wait_for(proposed.wait(),40)
   # Allow the proposal acknowledgement to finish before starting the closing turn.
   await asyncio.sleep(4)
   await room.local_participant.send_text("Thanks, that's it. I am done.",topic='lk.chat')
   await asyncio.sleep(7)
   assert not ended.is_set(), 'Closed without confirmation'
   await room.local_participant.send_text('Yes, save and close.',topic='lk.chat')
   await asyncio.wait_for(ended.wait(),40)
   records=(await client.get('/api/v1/workspace')).json()
   matches=[r for r in records if r['title']==title]
   assert len(matches)==1, 'Approved task was not saved exactly once'
   assert matches[0]['planned_days']==2
   assert {s['day'] for s in matches[0]['steps']}=={1,2}
   assert all(s['at'] for s in matches[0]['steps'])
   assert matches[0]['resources'] and matches[0]['outcome']
   print(json.dumps({'saved_before_close':True,'saved_once':True}),flush=True)
   (await client.delete('/api/v1/workspace/'+matches[0]['id'])).raise_for_status()
  finally:
   for task in tasks: task.cancel()
   await room.disconnect()
   await client.delete('/api/v1/voice/sessions/'+creds['session_id'])
asyncio.run(main())
