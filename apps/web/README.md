# Aboard web dashboard

TypeScript / Next.js dashboard + chat UI for Aboard Agent.

```bash
npm install
npm run dev
```

Widgets: calendar and timetable (live, from the Python daemon),
tasks, social stats, latest updates, approvals (placeholders for now).

## Data and configuration

The dashboard fetches today's calendar server-side from the Aboard API
(no CORS surface in the browser):

- `ABOARD_API_URL` — daemon base URL, default `http://localhost:8000`
- `NEXT_PUBLIC_ABOARD_DEMO=1` — preview the widgets with demo data,
  no Google account or daemon needed

On the daemon side, set `ABOARD_TIMEZONE` (e.g. `Asia/Shanghai`) so
"today" is your local day, and `ABOARD_DEMO_DATA=1` for demo events
from the API itself. The calendar API reports a `status`
(`demo` / `not_connected` / `never_synced` / `ok`) so the widgets can
show the right empty state instead of a blank card.
