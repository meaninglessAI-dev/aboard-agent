# Google setup (Calendar + Gmail)

Aboard uses **your own** Google Cloud project and OAuth client — bring
your own credentials, like your AI API key. This keeps your data between
you and Google, and avoids Google's restricted-scope verification and
annual CASA security assessment that a shared hosted app reading Gmail
would need. Setup takes about ten minutes, once.

> Just want to see the dashboard first? Skip Google entirely and use
> demo mode: `ABOARD_DEMO_DATA=1 aboard run`, or
> `NEXT_PUBLIC_ABOARD_DEMO=1 npm run dev` in `apps/web`.

## What Aboard can and cannot do

v0.2 phase A is **read-only**:

| Scope | What it allows | What Aboard does with it |
| --- | --- | --- |
| `calendar.readonly` | Read calendars and events | Syncs the next 30 days into local SQLite for the calendar/timetable widgets, agent tools, and briefing |
| `gmail.readonly` | Read mail | Syncs **metadata only** (subject, sender, date, snippet, labels) for the last 30 days of inbox; full thread bodies are fetched on demand when opened, never mirrored |
| `openid`, `email` | Identify the account | Shows which account is connected |

Aboard never requests full mailbox access (`mail.google.com`).

### Optional: approval-gated writes (phase B)

Write actions — creating events, drafting, sending — use separate
scopes (`calendar.events`, `gmail.compose`, `gmail.send`) that are
requested **only** when you opt in:

```bash
aboard connectors connect google --write
```

Even then, nothing runs on its own. Calling a write tool
(`calendar.create_event`, `gmail.create_draft`, `gmail.send`) queues a
pending approval showing exactly what would happen; it executes only
after you approve it in the dashboard or with
`aboard approvals approve <id>`, exactly once. Rejecting it means it
never runs.

## Step 1: Create a Google Cloud project

1. Go to [Google Cloud Console](https://console.cloud.google.com/) and
   sign in with the Google account whose calendar and mail you want
   Aboard to read.
2. Create a project (project picker, top left → **New project**), for
   example `aboard-agent`. No billing account is needed for these APIs.

## Step 2: Enable the APIs

In **APIs & Services → Library**, enable both:

- **Google Calendar API**
- **Gmail API**

## Step 3: Configure the OAuth consent screen

In **Google Auth Platform** (formerly APIs & Services → OAuth consent
screen):

- User type: **External**
- App name: `Aboard Agent` (this is your own instance — only you will
  see it)
- Support email: your email
- Scopes: add `calendar.readonly`, `gmail.readonly`, `openid`, `email`
  (you can also skip adding them here; Aboard requests them at connect
  time and Google shows them on the consent screen)

## Step 4: Publish to production — before connecting ⚠️

This is the step everyone misses:

- On the consent screen page, set **Publishing status** to
  **In production** (button: *Publish app*).

Apps left in **Testing** mode get refresh tokens that **expire after
7 days** — Calendar and Gmail scopes included. Aboard would silently
stop syncing a week later with an `invalid_grant` error. Tokens issued
while in Testing keep their 7-day expiry even after you publish, so
publish **first**, then connect.

Publishing your personal app does **not** require Google verification
for your own use. During consent you will see an "unverified app"
warning — expected for a personal project; choose **Advanced →
Continue**. The 100-user cap on unverified apps does not matter: your
project serves exactly one person, you.

## Step 5: Create the OAuth client

In **Credentials → Create credentials → OAuth client ID**:

- Application type: **Web application**
- Name: `Aboard Agent` (anything)
- Authorized redirect URI: `http://localhost:8765/oauth/callback`

Copy the **Client ID** and **Client secret**. Treat the secret like a
password: never commit it, never paste it into chat or issues.

## Step 6: Connect

```bash
export GOOGLE_CLIENT_ID="...apps.googleusercontent.com"
export GOOGLE_CLIENT_SECRET="..."
export ABOARD_TIMEZONE="Asia/Shanghai"   # your timezone, for "today"
aboard connectors connect google
```

Aboard prints an authorization URL and opens a local callback listener
on port 8765. Open the URL, pick your account, and consent. You should
land on a local "connected" page. Tokens are stored **encrypted** under
`~/.aboard` (override with `ABOARD_HOME`; supply your own encryption
key with `ABOARD_SECRET_KEY`).

## Step 7: Verify end to end

```bash
aboard doctor                          # Google connection status
aboard connectors status
aboard connectors sync google-calendar
aboard connectors sync gmail
aboard today                           # today's events, local time
aboard inbox                           # inbox highlights
aboard briefing                        # today's briefing
```

Then start the daemon and dashboard:

```bash
aboard run                             # API + scheduler (syncs + 08:00 briefing)
cd apps/web && npm install && npm run dev
```

The calendar, timetable, inbox, and latest-updates widgets should show
your real data. From here the scheduler keeps things fresh by itself:
calendar sync every 15 minutes, Gmail every 10, briefing daily at
08:00 local (with catch-up if the daemon was off).

## Environment variables

| Variable | Purpose |
| --- | --- |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Your OAuth client credentials |
| `ABOARD_TIMEZONE` | IANA timezone for "today" and job times (default: system local) |
| `ABOARD_HOME` | Data directory (default `~/.aboard`) |
| `ABOARD_SECRET_KEY` | Your own token-encryption key (default: generated key file, mode 0600) |
| `ABOARD_DEMO_DATA=1` | Demo calendar/inbox/briefing data, no Google needed |

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `invalid_grant` about a week after connecting | App was in Testing mode when you consented; refresh token expired | Publish to production (Step 4), then `aboard connectors connect google` again |
| `invalid_grant` immediately | Access revoked, or wrong client secret | Check the secret; reconnect; check third-party access in your Google account |
| `redirect_uri_mismatch` | Redirect URI in Google Cloud differs | It must be exactly `http://localhost:8765/oauth/callback` |
| "Google is not connected" | No tokens stored | Run Step 6; check `GOOGLE_CLIENT_ID`/`SECRET` are exported in that shell |
| Widgets say "never synced" | Connected, but no sync has run | `aboard connectors sync google-calendar` and `aboard connectors sync gmail`, or start `aboard run` and wait for the scheduler |
| Events on the wrong day | Timezone unset | Set `ABOARD_TIMEZONE` to your IANA zone and restart |
| Port 8765 already in use | Another process holds the callback port | Stop it, or wait and retry the connect command |
| API not enabled errors (403) | Calendar/Gmail API not enabled in the project | Step 2, in the same project as the OAuth client |

## Disconnecting and revoking

```bash
aboard connectors disconnect google    # deletes stored tokens locally
```

Also revoke access in your Google account under **Security →
Third-party access** to invalidate the grant on Google's side. Synced
metadata in `~/.aboard/aboard.db` stays until you delete it; removing
the whole `~/.aboard` directory resets Aboard's local state.

## FAQ

**Why not one shared Aboard Google app for everyone?**
Because a public app reading Gmail needs Google's restricted-scope
verification plus an annual paid CASA assessment, and your mail would
flow through someone else's credentials. Bring-your-own keeps the trust
boundary at you ↔ Google, matching the bring-your-own-AI-key design.

**Does Aboard store my email bodies?**
No. Only metadata and snippets for the last 30 days of inbox. A full
thread is fetched on demand when opened (`gmail.read_thread` tool) and
not persisted.

**Can I connect two Google accounts?**
Not yet in v0.2 — one account per Aboard instance. The schema leaves
room for multiple accounts later.

**Is my client secret sent anywhere besides Google?**
No. It is used only in the OAuth token exchange with Google, from your
machine.
