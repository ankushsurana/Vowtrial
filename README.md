# Vowtrail

A single-user voice assistant for commitments, goals, playbooks, people, projects, conversation recall and Google Calendar.

## Features

- Manual voice sessions using LiveKit and Gemini Live, with a separate confirmation before saving the current proposal and closing.
- Searchable conversation history, indexed local memory and explicit response preferences.
- Goals and playbooks with daily tasks, timeline, resource links and progress tracking.
- People/project relationships and deletion that preserves linked tasks.
- Google Calendar OAuth, schedule and availability lookup, and reviewed event creation.
- Durable in-app deadline and record-change notifications.

Wake-word activation is removed. Gmail sends, Calendar invitations, recurring-event creation, calendar editing/deletion and multi-user accounts are not implemented. The UI does not imply that a saved task has been completed.

## Local setup

Use Python 3.12 and Node 22. Copy `.env.example` to `.env`, choose a private passcode and random session secret, and configure your own LiveKit credentials. Never commit `.env` or your database.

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

Open http://localhost:5175. [Google Calendar setup](GOOGLE_CALENDAR_SETUP.md) explains OAuth configuration and consent. Audio and selected context are sent to your configured LiveKit/Gemini service during voice use. Provider usage may incur charges.

## Tests

From `backend`, run `.venv/Scripts/python.exe -m unittest discover -s tests -v`. From `frontend`, run `npm run build`. GitHub Actions also checks the Linux container build.

The `backend/tests/live_*.py` scripts use real provider quota and may create temporary test records. Run them deliberately against a disposable test environment, not as part of ordinary unit tests.

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md). The deployment package serves the UI and API at one HTTPS origin, runs the voice and reminder workers separately, and shares a persistent SQLite volume. It remains a **single-user application**: anyone given the passcode can access that user's records and connected Calendar. Do not distribute the passcode or market this build as a multi-user service.

The free hosting of a website does not make model inference or realtime media unlimited and free. Hosting needs persistent storage, enough memory for the agent, and an account you control. Ephemeral free hosts will lose SQLite records. Back up the database and encryption key securely; never commit backups to GitHub.
