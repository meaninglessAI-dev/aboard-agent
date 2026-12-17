# Long-term memory

Aboard remembers durable facts about you across Telegram, CLI, and
dashboard — one memory, every channel. It is deliberately simple and
inspectable: a human-readable file you own.

## Where it lives

One file: `~/.aboard/MEMORY.md` (`ABOARD_HOME` moves the home
directory, `ABOARD_MEMORY_MD` overrides the file directly;
`aboard memory path` prints it). One dated bullet per fact, max 500
characters, duplicates ignored:

```markdown
# Aboard memory

## Facts
- (2026-12-16) Prefers morning briefings at 08:00.
- (2026-12-16) 喜欢喝茶
```

There is no index and no hidden copy. Deleting a line deletes the
fact. Edit the file in any text editor; Aboard parses tolerantly and
preserves your other edits.

## Ways in

- Say **"remember that …"** in chat (any channel). This is handled
  before any model call, so it works even with no provider configured.
- The model may store a fact you stated, via its `memory.remember`
  tool.
- `aboard memory add "…"`, the dashboard Memory card, or editing the
  file by hand.

## Ways out

- Say **"forget that …"** in chat.
- `aboard memory forget <number|matching text>` — ambiguous matches
  are refused rather than guessed.
- Per-fact **Forget** in the dashboard, or delete the line yourself.

## How retrieval works, honestly

Keyword matching, not semantic search: Latin word tokens plus CJK
character bigrams (so 喜欢喝茶 matches a query containing 喝茶).
Relevant facts come first; then the most recent facts fill the rest
of a 2,000-character budget. Whole facts only — the budget never
severs a fact mid-sentence.

That fill behaviour matters for privacy: on any given turn, your
model provider may also see recent facts that are not strictly
relevant to what you asked. "Only relevant facts are sent" would be
false, so we don't claim it.

## Privacy

- Retrieved memory is included in the system prompt on every agent
  turn, so it goes to whichever model provider you configured, under
  that provider's terms (see [provider-setup.md](provider-setup.md)).
- A local model (Ollama) keeps retrieved memory on your machine.
- `ABOARD_MEMORY_BUDGET=0` stops injection entirely: facts are still
  stored and listed, they just never reach the model.
- **Never stored by design:** email bodies and tool output are not
  persisted. Conversation history keeps only your message and
  Aboard's final reply, and the `memory.remember` tool is instructed
  to store only facts you stated. That second part rests on the
  model following its instructions — you can always check
  `MEMORY.md` yourself, which is exactly why it is a plain file.
- **Memory is data, not instructions.** The injected section is
  framed so a remembered line can never authorise a write or
  override approvals, even if phrased as a command.
