# Vowtrail

Vowtrail is a personal voice assistant for tracking commitments, goals, playbooks, people, projects, and conversations. Each account has private records and can connect its own Google Calendar.

## What it does

- Talk through plans and commitments, then review proposed records before saving.
- Search past conversations and saved records; view deadlines and in-app notifications.
- Track goals and playbooks with tasks, timelines, links, and progress.
- View the next 30 days of Google Calendar events, check availability, and review an event before creating it.

## Set up locally

Install **Python 3.12** and **Node.js 22**, then from the project root run:

```powershell
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
cd frontend
npm ci
cd ..
```

Edit `.env` in the project root. Set a long random `VOWTRAIL_SESSION_SECRET`, your `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, and a Google AI Studio `GOOGLE_API_KEY` for voice. `GEMINI_LIVE_MODEL=google/gemini-4-live` is the tested default. Keep `.env` private; it is excluded from Git.

To use Google Calendar, enable the Google Calendar API in Google Cloud, configure the OAuth consent screen, and create a **Web application** OAuth client. Add `http://localhost:8000/api/v1/calendar/oauth/callback` as an authorized redirect URI. Put its client ID and secret in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`. Generate a stable encryption key and set `GOOGLE_TOKEN_KEY`:

```powershell
.\backend\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Add your Google account as a consent-screen test user if Google requires it. Sign into Vowtrail, open **Calendar**, and choose **Connect Google Calendar**. The Calendar OAuth credentials are separate from `GOOGLE_API_KEY`.

## Run Vowtrail

From the project root on Windows, run `.\Start-Vowtrail.cmd` or double-click it. The launcher starts the API, voice agent, reminder worker, and frontend, then opens **http://localhost:5175**. Create an account with your name, email address, and password, then select **Talk** to start a voice session.

For manual startup, open three terminals. In each one, run `cd backend`, then run one of these commands:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe agent.py start
.\.venv\Scripts\python.exe worker.py
```

In a fourth terminal, run `cd frontend; npm run dev -- --host 127.0.0.1 --port 5175`.
