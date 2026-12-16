"use client";

import { useState } from "react";

import type { MemoryFact, MemoryPayload } from "../../lib/memory";

export function MemoryWidget({ payload }: { payload: MemoryPayload }) {
  const [facts, setFacts] = useState<MemoryFact[]>(payload.facts);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function add() {
    const text = draft.trim();
    if (!text) return;
    setDraft("");
    setError(null);
    if (payload.status === "demo") {
      setFacts((current) => [...current, { text, date: null }]);
      return;
    }
    try {
      const response = await fetch("/api/memory", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!response.ok) throw new Error(`API ${response.status}`);
      const data = (await response.json()) as { fact: MemoryFact };
      setFacts((current) =>
        current.some((f) => f.text === data.fact.text)
          ? current
          : [...current, data.fact]);
    } catch {
      setError("Could not reach the daemon. Is `aboard run` up?");
    }
  }

  async function forget(index: number) {
    setError(null);
    if (payload.status === "demo") {
      setFacts((current) => current.filter((_, i) => i !== index));
      return;
    }
    try {
      const response = await fetch("/api/memory", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ selector: String(index + 1) }),
      });
      if (!response.ok) throw new Error(`API ${response.status}`);
      setFacts((current) => current.filter((_, i) => i !== index));
    } catch {
      setError("Could not reach the daemon. Is `aboard run` up?");
    }
  }

  return (
    <article className="card">
      <h2>
        Memory
        {facts.length > 0 && <span className="badge">{facts.length}</span>}
      </h2>
      {payload.status === "api_unreachable" ? (
        <div className="empty">
          <p className="empty-title">Daemon unreachable</p>
          <p>Start the Aboard API to see remembered facts.</p>
        </div>
      ) : (
        <>
          {facts.length === 0 ? (
            <div className="empty">
              <p className="empty-title">Nothing remembered yet</p>
              <p>Say “remember that…” in chat, or add a fact below.</p>
            </div>
          ) : (
            <ul className="memory-list">
              {facts.map((fact, index) => (
                <li key={`${index}-${fact.text}`}>
                  <span>
                    {fact.date && <span className="memory-date">{fact.date} </span>}
                    {fact.text}
                  </span>
                  <button
                    type="button"
                    aria-label={`Forget: ${fact.text}`}
                    onClick={() => void forget(index)}
                  >
                    Forget
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="chat-input">
            <input
              value={draft}
              placeholder="Remember that…"
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") void add();
              }}
            />
            <button type="button" onClick={() => void add()}>
              Add
            </button>
          </div>
        </>
      )}
      {error && <p className="approval-error">{error}</p>}
    </article>
  );
}
