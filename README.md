# Vowtrail

A voice assistant with private user accounts for commitments, goals, playbooks, people, projects, conversation recall and Google Calendar.

## Features

- Manual voice sessions using LiveKit and Gemini Live, with a separate confirmation before saving the current proposal and closing.
- Searchable conversation history, indexed local memory and explicit response preferences.
- Goals and playbooks with daily tasks, timeline, resource links and progress tracking.
- People/project relationships and deletion that preserves linked tasks.
- Google Calendar OAuth, schedule and availability lookup, and reviewed event creation.
- Durable in-app deadline and record-change notifications.

Wake-word activation is removed. Gmail sends, Calendar invitations, recurring-event creation, calendar editing/deletion and multi-user accounts are not implemented. The UI does not imply that a saved task has been completed.

## Local setup

Use Python 3.12 and Node 22. Copy `.env.example` to `.env`, choose a private bootstrap password and random session secret, and configure LiveKit credentials plus a Google AI Studio `GOOGLE_API_KEY`. Voice uses direct Gemini Live by default. Set `VOWTRAIL_VOICE_PROVIDER=livekit` to use LiveKit Inference when that project has available realtime capacity. The Calendar OAuth client ID and secret do not replace this key. Never commit `.env` or your database.

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5175
```

In three separate terminals, from `backend`:

```powershell
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
.venv/Scripts/python.exe agent.py start
.venv/Scripts/python.exe worker.py
```

Open http://localhost:5175. [Google Calendar setup](GOOGLE_CALENDAR_SETUP.md) explains OAuth configuration and consent. LiveKit transports the audio room; direct Gemini Live runs the voice model by default. LiveKit Inference is selectable. Audio and relevant context are sent to the selected services during voice use. Provider usage may incur charges.

## Start everything on Windows

After the initial installation, double-click `Start-Vowtrail.cmd` or run `.\Start-Vowtrail.cmd` from the project root. It starts the API, voice agent, reminders and frontend in the background, checks HTTP readiness and opens the app. Matching services from this workspace are reused; conflicting ports are reported instead of starting duplicates. Logs stay in `backend/` and `frontend/`. Use `-NoBrowser` to skip opening the browser or `-CheckOnly` to check prerequisites without launching anything. This is the local development launcher; use Docker Compose for production.

## Tests

From `backend`, run `.venv/Scripts/python.exe -m unittest discover -s tests -v`. From `frontend`, run `npm run build`. GitHub Actions also checks the Linux container build.

The `backend/tests/live_*.py` scripts use real provider quota and may create temporary test records. Run them deliberately against a disposable test environment, not as part of ordinary unit tests.

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md). The deployment package serves the UI and API at one HTTPS origin, runs the voice and reminder workers separately, and shares a persistent SQLite volume. Each account signs in with an email username and password. Signup accepts name, email username and password (12+ characters). Passwords use salted PBKDF2-SHA256 with 600,000 iterations. Sessions are stored server-side, expire after 12 hours, and are revoked on logout. All data and voice tools enforce owner scope; even the admin account cannot read another user's records through these APIs.

On the first migration, `test123@gmail.com` keeps the existing `local-demo-user` records, preferences and Google Calendar connection. Its initial password comes from the existing `VOWTRAIL_DEMO_PASSCODE` environment variable; it is hashed once and is not reset on subsequent starts. Never publish that value. New accounts receive the `user` role and must connect their own Google Calendar. The migrated owner has the `admin` role; no cross-user data browser or role-management endpoints are exposed.

Email usernames are not email-verified. Password reset, account recovery and email delivery are not included in this build. Account switching unmounts the previous workspace and clears its local UI state.

The free hosting of a website does not make model inference or realtime media unlimited and free. Hosting needs persistent storage, enough memory for the agent, and an account you control. Ephemeral free hosts will lose SQLite records. Back up the database and encryption key securely; never commit backups to GitHub.
