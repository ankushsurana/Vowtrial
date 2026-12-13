import os,time,statistics,json
import httpx
from dotenv import load_dotenv
from pathlib import Path
load_dotenv(Path(__file__).resolve().parents[2]/'.env')
with httpx.Client(base_url='http://127.0.0.1:8000',timeout=5) as c:
 c.post('/api/v1/auth/login',json={'username':os.getenv('VOWTRAIL_TEST_EMAIL','test123@gmail.com'),'password':os.getenv('VOWTRAIL_TEST_PASSWORD') or os.environ['VOWTRAIL_DEMO_PASSCODE']}).raise_for_status()
 total=[];database=[]
 for i in range(50):
  t=time.perf_counter();r=c.get('/api/v1/recall',params={'q':['goals','Python','commitments','what did we discuss','drafts'][i%5]});r.raise_for_status();total.append((time.perf_counter()-t)*1000);database.append(r.json()['retrieval_ms'])
 print(json.dumps({'requests':len(total),'local_http_median_ms':round(statistics.median(total),2),'local_http_p95_ms':round(sorted(total)[47],2),'local_http_max_ms':round(max(total),2),'database_median_ms':round(statistics.median(database),2),'database_p95_ms':round(sorted(database)[47],2)}))
