# Telegram setup guide

Talk to Aboard from Telegram: `/today`, `/inbox`, `/briefing`,
`/approvals` with inline Approve/Reject buttons, plus your 08:00
briefing pushed to you. Same agent core and approval queue as the
dashboard.

## Bring your own bot

Aboard has no shared bot. You create your own with
[@BotFather](https://t.me/BotFather) and Aboard runs it for you —
the same bring-your-own philosophy as Google credentials and AI keys.
Your bot talks only to your Aboard instance, and only you (the paired
owner) can command it.

## Setup (about 3 minutes)

### 1. Create the bot

1. Open [@BotFather](https://t.me/BotFather) in Telegram.
2. Send `/newbot`, choose a display name (e.g. "My Aboard") and a
   username ending in `bot` (e.g. `my_aboard_bot`).
3. BotFather replies with a token like `123456789:AAE...`.

> ⚠️ The token is a password — anyone holding it controls your bot.
> Never commit it, paste it into a chat/issue, or share screenshots of
> it. Aboard reads it from the environment only and never logs it.

### 2. Give Aboard the token

```bash
export TELEGRAM_BOT_TOKEN="123456789:AAE..."
aboard doctor
```

`doctor` should report `Telegram: bot @your_bot reachable, no owner
paired yet`. If it says the token is not set, the variable didn't
reach the process — export it in the same shell (or your service
manager's environment) that runs `aboard run`.

### 3. Pair yourself as owner

```bash
aboard channels pair-code telegram
```

This prints a one-time code, valid 15 minutes:

```text
/start AbC123...
```

Open a **private** chat with your bot and send that exact message.
The bot replies "Paired ✅". From now on only your Telegram account
can command it — everyone else is ignored, and group chats are
ignored entirely.

### 4. Run the daemon

```bash
aboard run
```

With the token set, `aboard run` starts Telegram long polling
alongside the API and scheduler, and registers the command menu.
No public URL or port forwarding is needed: Aboard polls Telegram,
Telegram never connects to you.

## Commands

| Command | What it does |
|---|---|
| `/today` | Today's calendar in your local time |
| `/inbox` | Inbox highlights (unread ●, important ⭐) |
| `/briefing` | Generate today's briefing now |
| `/approvals` | Pending approvals, with Approve/Reject buttons |
| `/help` | Command list |

Free-text chat arrives with the agent loop (v0.4). Until then the bot
answers commands only.

## Approvals

When a gated action is queued (create event, draft, send email),
Aboard pushes it to your Telegram with ✅ Approve / 🚫 Reject buttons
showing exactly what would happen. Approving executes it exactly
once, through the same queue as the dashboard and CLI; the message
then edits itself to show the outcome. Only the paired owner can
decide — buttons tapped by anyone else do nothing.

## Daily briefing push

The 08:00 briefing job pushes the briefing to your Telegram after
generating it. To turn the push off (the dashboard and `/briefing`
still work):

```bash
export ABOARD_TELEGRAM_BRIEFING=0
```

## Privacy — read this

Telegram bot chats are **not end-to-end encrypted**. Briefings, inbox
subjects, and approval descriptions transit and rest on Telegram's
servers under Telegram's privacy policy. Aboard sends only what the
commands and pushes above describe, and only to your paired chat —
but if that trade-off doesn't suit you, disable the briefing push
and use the dashboard, or skip the channel entirely. The token and
pairing never leave your machine.

## Environment variables

| Variable | Purpose |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Your BotFather token. Unset = channel off. |
| `ABOARD_TELEGRAM_BRIEFING` | `0` disables the 08:00 briefing push. |
| `ABOARD_TIMEZONE` | Your timezone, e.g. `Asia/Shanghai` (briefing/today). |

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `doctor` says token not set | Variable not exported in the daemon's environment. |
| Bot doesn't reply at all | Daemon not running, or you haven't paired (step 3). Unpaired senders are ignored by design. |
| "This bot is private…" reply | You're not paired yet — generate a code and send `/start <code>` in a private chat. |
| Pairing code rejected | Codes expire in 15 minutes and work once. Generate a fresh one. |
| `Telegram conflict (409)` | Another Aboard instance is polling the same bot, or a webhook is set on it. Run one instance per bot; if you experimented with webhooks, delete the webhook via BotFather/API. Aboard backs off and recovers once the conflict clears. |
| Commands reply "Google not connected" | Telegram works; connect Google first — see the [Google setup guide](google-setup.md). |
| No 08:00 briefing push | Check `ABOARD_TELEGRAM_BRIEFING` isn't `0`, the daemon was running, and you're paired (`aboard channels list`). |

## Unpair / revoke

```bash
aboard channels reset telegram   # unpair owner, invalidate codes
aboard channels list             # verify
```

To kill the bot entirely, send `/deletebot` to BotFather (or
`/revoke` to rotate the token, then update `TELEGRAM_BOT_TOKEN`).
If you ever suspect the token leaked, revoke it immediately — that
invalidates the old one everywhere.

## FAQ

**Why not one shared Aboard bot?** A shared bot would route your
calendar, inbox subjects, and approvals through someone else's
server. Your bot + your instance keeps the data path yours.

**Can other people use my bot?** No. Deny-by-default pairing means
only your account gets answers; everyone else is ignored.

**Does it work behind NAT / at home?** Yes — long polling is an
outbound connection from Aboard to Telegram. No public URL needed.
(Webhook mode for VPS deployments is optional later work.)

## Optional: webhook mode (VPS with public HTTPS)

Long polling is the default and needs no public URL. If Aboard runs
on a VPS behind public HTTPS, webhook delivery is available instead:

```bash
export ABOARD_TELEGRAM_WEBHOOK_URL="https://your-host.example/api/telegram/webhook"
export ABOARD_TELEGRAM_WEBHOOK_SECRET="a-long-random-string"
aboard run
```

On startup Aboard calls `setWebhook` with that secret; every
delivery must carry it in the `X-Telegram-Bot-Api-Secret-Token`
header (verified constant-time) or it is rejected. Routing is
identical to polling. The two modes are mutually exclusive on
Telegram's side: switching back is just unsetting the variables —
polling startup deletes any webhook first. Keep the secret private;
anyone who knows it can post fake updates to your endpoint (they
still cannot command the agent without being the paired owner).
