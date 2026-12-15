/** Calendar data for the dashboard widgets (issue #3). */

export type CalendarStatus =
  | "demo"
  | "not_connected"
  | "never_synced"
  | "ok"
  | "api_unreachable";

export interface CalendarEvent {
  calendar_id: string;
  event_id: string;
  summary: string | null;
  description: string | null;
  location: string | null;
  /** UTC ISO for timed events; YYYY-MM-DD for all-day events. */
  start_utc: string;
  end_utc: string | null;
  all_day: number;
  status: string | null;
}

export interface TodayPayload {
  events: CalendarEvent[];
  status: CalendarStatus;
  timezone: string;
  date: string;
}

const API_URL = process.env.ABOARD_API_URL ?? "http://localhost:8000";

/** Sample events so contributors can see the widgets without Google. */
export function demoEvents(now = new Date()): CalendarEvent[] {
  const at = (hour: number, minute: number) => {
    const d = new Date(now);
    d.setHours(hour, minute, 0, 0);
    return d.toISOString();
  };
  const date = now.toISOString().slice(0, 10);
  const base = {
    calendar_id: "demo", description: null, status: "confirmed",
  };
  return [
    { ...base, event_id: "demo-all-day", summary: "Demo: all-day reminder",
      location: null, start_utc: date, end_utc: date, all_day: 1 },
    { ...base, event_id: "demo-0", summary: "Demo: team standup",
      location: "Video call", start_utc: at(9, 0), end_utc: at(9, 30), all_day: 0 },
    { ...base, event_id: "demo-1", summary: "Demo: focus block",
      location: null, start_utc: at(10, 0), end_utc: at(12, 0), all_day: 0 },
    { ...base, event_id: "demo-2", summary: "Demo: lunch with a friend",
      location: "Cafe", start_utc: at(12, 30), end_utc: at(13, 30), all_day: 0 },
    { ...base, event_id: "demo-3", summary: "Demo: gym",
      location: null, start_utc: at(18, 0), end_utc: at(19, 0), all_day: 0 },
  ];
}

/** Fetch today's events from the Python daemon (server-side, no CORS). */
export async function fetchToday(): Promise<TodayPayload> {
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const date = new Date().toISOString().slice(0, 10);
  if (process.env.NEXT_PUBLIC_ABOARD_DEMO === "1") {
    return { events: demoEvents(), status: "demo", timezone, date };
  }
  try {
    const response = await fetch(`${API_URL}/api/calendar/today`, {
      cache: "no-store",
    });
    if (!response.ok) throw new Error(`API ${response.status}`);
    return (await response.json()) as TodayPayload;
  } catch {
    return { events: [], status: "api_unreachable", timezone, date };
  }
}

export function formatTime(iso: string, timeZone?: string): string {
  return new Date(iso).toLocaleTimeString([], {
    hour: "2-digit", minute: "2-digit", hour12: false,
    ...(timeZone ? { timeZone } : {}),
  });
}
