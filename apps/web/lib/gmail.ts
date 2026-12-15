/** Inbox highlights data for the dashboard widget (issue #5). */

import type { CalendarStatus } from "./calendar";

export type InboxStatus = CalendarStatus;

export interface InboxMessage {
  message_id: string;
  thread_id: string | null;
  subject: string | null;
  sender: string | null;
  internal_date_ms: number | null;
  snippet: string | null;
  unread: number;
  important: number;
}

export interface HighlightsPayload {
  messages: InboxMessage[];
  status: InboxStatus;
}

const API_URL = process.env.ABOARD_API_URL ?? "http://localhost:8000";

export function demoMessages(now = Date.now()): InboxMessage[] {
  const samples: Array<[string, string, string, number, number, number]> = [
    ["Demo: invoice due Friday", "Billing <billing@example.com>",
     "Your invoice is ready — payment due this Friday.", 1, 1, 35],
    ["Demo: flight confirmation", "Airline <no-reply@example.com>",
     "You are checked in. Boarding pass attached.", 1, 1, 180],
    ["Demo: weekly newsletter", "Digest <digest@example.com>",
     "This week in open source: agents, dashboards, and more.", 0, 0, 300],
    ["Demo: meeting notes", "Team <team@example.com>",
     "Notes and action items from today's sync.", 0, 0, 1560],
  ];
  return samples.map(([subject, sender, snippet, unread, important, mins], i) => ({
    message_id: `demo-${i}`, thread_id: `demo-thread-${i}`,
    subject, sender, snippet, unread, important,
    internal_date_ms: now - mins * 60_000,
  }));
}

/** Fetch inbox highlights from the Python daemon (server-side, no CORS). */
export async function fetchHighlights(limit = 8): Promise<HighlightsPayload> {
  if (process.env.NEXT_PUBLIC_ABOARD_DEMO === "1") {
    return { messages: demoMessages().slice(0, limit), status: "demo" };
  }
  try {
    const response = await fetch(
      `${API_URL}/api/gmail/highlights?limit=${limit}`, { cache: "no-store" });
    if (!response.ok) throw new Error(`API ${response.status}`);
    return (await response.json()) as HighlightsPayload;
  } catch {
    return { messages: [], status: "api_unreachable" };
  }
}

/** "Name <a@b.c>" -> "Name"; bare addresses stay as-is. */
export function senderName(sender: string | null): string {
  if (!sender) return "(unknown sender)";
  const match = sender.match(/^\s*"?([^"<]+?)"?\s*</);
  return match ? match[1].trim() : sender;
}

export function relativeTime(ms: number | null, now = Date.now()): string {
  if (!ms) return "";
  const minutes = Math.max(0, Math.round((now - ms) / 60_000));
  if (minutes < 1) return "now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days}d ago`;
}
