# Google setup (Calendar + Gmail)

Aboard uses **your own** Google Cloud project and OAuth client — bring
your own credentials, like your AI API key. This keeps your data between
you and Google, and avoids Google's restricted-scope verification/CASA
process that a shared hosted app would need.

## Steps

1. Go to [Google Cloud Console](https://console.cloud.google.com/) and
   create a project (e.g. `aboard-agent`).
2. Enable the **Google Calendar API** and **Gmail API**
   (APIs & Services → Library).
3. Configure the OAuth consent screen (Google Auth Platform):
   - User type: **External**
   - App name: `Aboard Agent` (your own instance)
   - Scopes: `calendar.readonly`, `gmail.readonly`, `openid`, `email`
4. **Publish the app to “In production” before connecting.**
   Apps left in “Testing” mode get refresh tokens that expire after
   7 days. Publishing your personal app does not require Google
   verification for your own use; you will see an “unverified app”
   warning during consent — that is expected for a personal project.
5. Create an OAuth client (Credentials → Create credentials →
   OAuth client ID):
   - Application type: **Web application**
   - Authorized redirect URI: `http://localhost:8765/oauth/callback`
6. Export the credentials and connect:

   ```bash
   export GOOGLE_CLIENT_ID="...apps.googleusercontent.com"
   export GOOGLE_CLIENT_SECRET="..."
   aboard connectors connect google
   ```

7. Verify with `aboard doctor` and `aboard connectors status`.

## Security notes

- Read-only scopes in v0.2 phase A. Write actions (create event, draft,
  send) arrive approval-gated in phase B; Aboard never requests full
  mailbox access.
- Refresh tokens are stored encrypted at rest under `~/.aboard`
  (override with `ABOARD_HOME`; supply your own key with
  `ABOARD_SECRET_KEY`).
- Disconnect any time with `aboard connectors disconnect google`, and
  revoke access in your Google account's third-party access page.
- If you see `invalid_grant`, your refresh token expired or was
  revoked — most commonly because the app was still in Testing mode.
  Publish to production, then reconnect.
