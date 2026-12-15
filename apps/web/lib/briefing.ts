/** Daily briefing data for the Latest updates widget (issue #7). */

export interface Briefing {
  id?: number;
  created_utc: string;
  date: string;
  title: string;
  body: string;
  event_count: number;
  unread_count: number;
}

export interface BriefingPayload {
  briefing: Briefing | null;
  status: "ok" | "none" | "api_unreachable" | "demo";
}

const API_URL = process.env.ABOARD_API_URL ?? "http://localhost:8000";

function demoBriefing(): Briefing {
  const today = new Date();
  return {
    created_utc: today.toISOString(),
    date: today.toISOString().slice(0, 10),
    title: "Morning briefing (demo)",
    body: [
      "Today",
      "- all day · Demo: all-day reminder",
      "- 09:00 · Demo: team standup · Video call",
      "- 18:00 · Demo: gym",
      "",
      "Needs attention",
      "- Billing: Demo: invoice due Friday",
      "",
      "Good to know",
      "- 4 timed event(s), 1 all-day, 2 unread email(s).",
    ].join("\n"),
    event_count: 5,
    unread_count: 2,
  };
}

export async function fetchBriefing(): Promise<BriefingPayload> {
  if (process.env.NEXT_PUBLIC_ABOARD_DEMO === "1") {
    return { briefing: demoBriefing(), status: "demo" };
  }
  try {
    const response = await fetch(`${API_URL}/api/briefing/latest`, {
      cache: "no-store",
    });
    if (!response.ok) throw new Error(`API ${response.status}`);
    return (await response.json()) as BriefingPayload;
  } catch {
    return { briefing: null, status: "api_unreachable" };
  }
}
