"use client";

import { useState } from "react";

import type { Approval, ApprovalsPayload } from "../../lib/approvals";

export function ApprovalsWidget({ payload }: { payload: ApprovalsPayload }) {
  const [items, setItems] = useState<Approval[]>(payload.approvals);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function decide(id: number, action: "approve" | "reject") {
    if (payload.status === "demo") {
      setItems((current) => current.filter((item) => item.id !== id));
      return;
    }
    setBusy(id);
    setError(null);
    try {
      const response = await fetch(`/api/approvals/${id}/${action}`, {
        method: "POST",
      });
      if (!response.ok) throw new Error(`API ${response.status}`);
      setItems((current) => current.filter((item) => item.id !== id));
    } catch {
      setError("Could not reach the daemon. Try `aboard approvals list`.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <article className="card">
      <h2>
        Approvals
        {items.length > 0 && <span className="badge">{items.length} pending</span>}
      </h2>
      {payload.status === "api_unreachable" ? (
        <div className="empty">
          <p className="empty-title">Daemon unreachable</p>
          <p>Start the Aboard API to review pending actions.</p>
        </div>
      ) : items.length === 0 ? (
        <div className="empty">
          <p className="empty-title">Nothing waiting 🎉</p>
          <p>Actions that need your approval will appear here.</p>
        </div>
      ) : (
        <ul className="approval-list">
          {items.map((item) => (
            <li key={item.id}>
              <p className="approval-description">{item.description}</p>
              <div className="approval-actions">
                <button
                  type="button" disabled={busy === item.id}
                  onClick={() => decide(item.id, "approve")}
                >
                  Approve
                </button>
                <button
                  type="button" disabled={busy === item.id}
                  onClick={() => decide(item.id, "reject")}
                >
                  Reject
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {error && <p className="approval-error">{error}</p>}
    </article>
  );
}
