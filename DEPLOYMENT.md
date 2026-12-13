# Deploy Vowtrail

## Hosting requirements

Use a Linux server with Docker Compose, persistent disk and enough RAM for the Python voice worker (2 GB or more recommended for initial testing). Oracle Cloud Always Free may fit within its eligible compute/storage quotas, subject to capacity and account verification. Do not select paid resources. No account or server has been provisioned by this repository.

Render's free web instances lose local files on restart and sleep when idle; they are unsuitable for this SQLite deployment. Static hosting alone cannot run the API, voice worker or reminders. LiveKit/Gemini usage remains subject to provider quotas and pricing. There is no promise of unlimited free use.

## Deploy after provisioning your server

1. Clone `https://github.com/ankushsurana/Vowtrial.git` onto the server.
2. Point a hostname you control to the server. Allow inbound TCP 80/443. Do not expose port 8000. Allow outbound HTTPS and the networking required by LiveKit.
3. Copy `.env.example` to `.env`. Generate new private production secrets; never reuse a publicly shared/demo passcode. Set:
   - `VOWTRAIL_ENV=production`
   - `VOWTRAIL_DOMAIN=your-hostname` (without scheme)
   - `FRONTEND_URL=https://your-hostname`
   - `GOOGLE_REDIRECT_URI=https://your-hostname/api/v1/calendar/oauth/callback`
   - `VOWTRAIL_DB_PATH=/data/vowtrail.db`
   - `VOWTRAIL_COOKIE_SECURE=true`
   - Your LiveKit and Google OAuth credentials.
   - A stable `GOOGLE_TOKEN_KEY`: generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` in a private terminal.
4. Register the HTTPS callback in the Google OAuth client and add your account to Google test users if required.
5. Run `docker compose up -d --build`. Caddy obtains HTTPS certificates for the configured hostname.
6. Check `docker compose ps`, `docker compose logs --tail=50 api agent reminders` and `/api/v1/health` over HTTPS. Avoid access logs that record OAuth authorization codes.
7. Sign into the public URL and reconnect Google Calendar. Confirm schedule lookup and availability, then deliberately review a test event before creating it. Verify manual voice, saving and notifications.

The local database is not uploaded automatically. The first deployment starts empty. Migrate personal records only through a deliberate encrypted backup/restore process with services stopped. Keep the encryption key with the backup, outside GitHub. Never run `docker compose down -v` on a deployment whose data you want to keep.

Use one API replica with the included database-backed sign-in throttle. Accounts are isolated by ownership; scaling SQLite across multiple hosts is not supported. Email verification and password recovery are not implemented. Configure provider spending limits and stop usage when free quotas are exhausted.

## Verification status

Unit tests and frontend build can run locally without external credentials. The container build is checked by GitHub Actions. A working cloud deployment still requires the hosting account, server and hostname; Docker files alone do not constitute a live service.
