# Google Calendar setup

The Calendar tab supports Google account connection, primary-calendar event lookup, busy-period lookup, confirmed event creation, and disconnect. Manual voice supports the same lookups and event proposals. Wake-word activation has been removed.

1. In Google Cloud Console, enable the Google Calendar API.
2. Configure the Google Auth Platform consent screen. Add your account as a test user if the app is in testing.
3. Create a Web application OAuth client with this exact authorized redirect URI:
   `http://localhost:8000/api/v1/calendar/oauth/callback`
4. Add these values to the root `.env` (never frontend code):
   ```env
   GOOGLE_CLIENT_ID=your-client-id
   GOOGLE_CLIENT_SECRET=your-client-secret
   GOOGLE_REDIRECT_URI=http://localhost:8000/api/v1/calendar/oauth/callback
   FRONTEND_URL=http://localhost:5175
   ```
   A `GOOGLE_TOKEN_KEY` encryption key is generated locally during setup. Keep it private and stable; changing it requires reconnection.
5. Restart the API and voice worker, sign into Vowtrail at `http://localhost:5175`, open Calendar, then Connect Google Calendar. Use localhost consistently so the signed session cookie reaches the callback.

The backend uses OAuth state bound to the signed-in user, PKCE, encrypted tokens, automatic token refresh, expiring proposals and stable Google event IDs for retry protection. It requests `calendar.events` and `calendar.freebusy`. No OAuth credentials enter the voice model.

Only your primary calendar is supported. All-day and recurring occurrences are displayed; event editing/deletion, recurrence creation, invitations and record-to-event linking are not included in this first version. Existing Google events can be managed using their Open in Google Calendar link. Availability is a snapshot of busy periods, not proof of personal availability. Disconnect removes local credentials; revoke access in your Google Account permissions if desired.

Official references:
- https://developers.google.com/identity/protocols/oauth2/web-server
- https://developers.google.com/workspace/calendar/api/v3/reference/events/insert
- https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query
