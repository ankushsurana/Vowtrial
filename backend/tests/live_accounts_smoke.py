"""Real-provider smoke checks using disposable accounts, never the owner's memories.
Run from backend with the local API and voice worker running. Uses provider quota.
"""
import os,secrets,subprocess,sys
from pathlib import Path
import httpx
from dotenv import load_dotenv
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
load_dotenv(Path(__file__).resolve().parents[2]/'.env')

def main():
    email='voice-smoke-'+secrets.token_hex(8)+'@example.invalid'
    password=secrets.token_urlsafe(28)
    uid=None
    try:
        with httpx.Client(base_url='http://127.0.0.1:8000',timeout=45) as client:
            r=client.post('/api/v1/auth/signup',json={'name':'Disposable voice test','username':email,'password':password});r.raise_for_status();uid=r.json()['id']
        env=os.environ.copy();env['VOWTRAIL_TEST_EMAIL']=email;env['VOWTRAIL_TEST_PASSWORD']=password
        for name in ['live_voice_smoke.py','live_closing_smoke.py','live_plan_smoke.py']:
            print('Running',name,flush=True)
            subprocess.run([sys.executable,str(Path(__file__).with_name(name))],env=env,check=True,timeout=210)
        print('Isolated voice account passed live audio, confirmed saving, closing and roadmap checks.',flush=True)
    finally:
        if uid:
            from app.main import db
            # Only delete the exact synthetic account this run created, never a real user's data.
            with db() as c:
                row=c.execute('SELECT email FROM users WHERE id=?',(uid,)).fetchone()
                if row and row['email']==email and email.startswith('voice-smoke-'):
                    for table in ['graph_edges','workspace_versions','workspace_records','conversation_messages','conversation_sessions','pending_actions','reminder_jobs','notifications','activity_logs','commitments','people','projects','calendar_proposals','calendar_oauth','calendar_connections','auth_sessions']:
                        c.execute(f'DELETE FROM {table} WHERE user_id=?',(uid,))
                    c.execute('DELETE FROM users WHERE id=?',(uid,))
                    print('Disposable voice account removed.',flush=True)
if __name__=='__main__':main()
