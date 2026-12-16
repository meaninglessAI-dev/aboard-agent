"use client";

import { useState } from "react";

import type { ChatMessage, ChatPayload } from "../../lib/chat";

export function ChatWidget({ payload }: { payload: ChatPayload }) {
  const [messages, setMessages] = useState<ChatMessage[]>(payload.messages);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    setError(null);
    setMessages((current) => [...current, { role: "user", content: text }]);
    if (payload.status === "demo") {
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          content:
            "Demo mode — this reply is canned. Run the daemon with a " +
            "provider configured for real chat.",
        },
      ]);
      return;
    }
    setBusy(true);
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      if (!response.ok) throw new Error(`API ${response.status}`);
      const data = (await response.json()) as { reply: string };
      setMessages((current) => [
        ...current,
        { role: "assistant", content: data.reply },
      ]);
    } catch {
      setError("Could not reach the daemon. Is `aboard run` up?");
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    setMessages([]);
    setError(null);
    if (payload.status !== "demo") {
      try {
        await fetch("/api/chat/reset", { method: "POST" });
      } catch {
        setError("Could not reach the daemon to reset.");
      }
    }
  }

  return (
    <article className="card chat-card">
      <h2>
        Chat
        <button type="button" className="chat-reset" onClick={reset}>
          New conversation
        </button>
      </h2>
      {payload.status === "api_unreachable" ? (
        <div className="empty">
          <p className="empty-title">Daemon unreachable</p>
          <p>Start the Aboard API to chat with your agent.</p>
        </div>
      ) : (
        <>
          <div className="chat-log">
            {messages.length === 0 && (
              <p className="empty">
                Ask about your day — “what&apos;s on tomorrow?” Writes
                still need your approval above.
              </p>
            )}
            {messages.map((message, index) => (
              <p key={index} className={`chat-message chat-${message.role}`}>
                {message.content}
              </p>
            ))}
            {busy && <p className="chat-message chat-assistant">Thinking…</p>}
          </div>
          <div className="chat-input">
            <input
              value={draft}
              placeholder="Talk to Aboard…"
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") void send();
              }}
            />
            <button type="button" disabled={busy} onClick={() => void send()}>
              Send
            </button>
          </div>
        </>
      )}
      {error && <p className="approval-error">{error}</p>}
    </article>
  );
}
