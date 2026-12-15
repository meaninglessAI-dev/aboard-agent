import type { CalendarEvent, CalendarStatus } from "../../lib/calendar";
import { formatTime } from "../../lib/calendar";
import type { InboxMessage, InboxStatus } from "../../lib/gmail";
import { relativeTime, senderName } from "../../lib/gmail";
import type { BriefingPayload } from "../../lib/briefing";

const EMPTY_STATES: Record<string, { title: string; body: string }> = {
  not_connected: {
    title: "Google not connected",
    body: "Run `aboard connectors connect google` to link your calendar.",
  },
  never_synced: {
    title: "Connected, never synced",
    body: "Run `aboard connectors sync google-calendar` for the first sync.",
  },
  api_unreachable: {
    title: "Daemon unreachable",
    body: "Start the Aboard API (default http://localhost:8000), or set NEXT_PUBLIC_ABOARD_DEMO=1 to preview with demo data.",
  },
  empty: {
    title: "Nothing scheduled 🎉",
    body: "Your day is clear.",
  },
};

function EmptyState({ status }: { status: CalendarStatus }) {
  const state = EMPTY_STATES[status] ?? EMPTY_STATES.empty;
  return (
    <div className="empty">
      <p className="empty-title">{state.title}</p>
      <p>{state.body}</p>
    </div>
  );
}

export function CalendarWidget({
  events, status, timezone,
}: { events: CalendarEvent[]; status: CalendarStatus; timezone?: string }) {
  const now = Date.now();
  const timed = events.filter((e) => !e.all_day);
  const nextUp = timed.find((e) => new Date(e.start_utc).getTime() >= now);
  return (
    <article className="card">
      <h2>Calendar — today</h2>
      {events.length === 0 ? (
        <EmptyState status={status} />
      ) : (
        <ul className="event-list">
          {events.map((event) => (
            <li
              key={event.event_id}
              className={nextUp?.event_id === event.event_id ? "next-up" : ""}
            >
              <span className="event-time">
                {event.all_day ? "all day" : formatTime(event.start_utc, timezone)}
              </span>
              <span>
                {event.summary ?? "(no title)"}
                {nextUp?.event_id === event.event_id && (
                  <span className="badge">next up</span>
                )}
                {event.location && (
                  <span className="event-location"> · {event.location}</span>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}

const HOUR_PX = 44;

export function TimetableWidget({
  events, status, timezone,
}: { events: CalendarEvent[]; status: CalendarStatus; timezone?: string }) {
  const timed = events
    .filter((e) => !e.all_day)
    .map((e) => ({
      event: e,
      start: new Date(e.start_utc),
      end: e.end_utc ? new Date(e.end_utc) : new Date(e.start_utc),
    }))
    .sort((a, b) => a.start.getTime() - b.start.getTime());
  const allDay = events.filter((e) => e.all_day);

  if (events.length === 0) {
    return (
      <article className="card">
        <h2>Timetable</h2>
        <EmptyState status={status} />
      </article>
    );
  }

  const startHour = Math.min(8, ...timed.map((t) => t.start.getHours()));
  const endHour = Math.max(
    18, ...timed.map((t) => t.end.getHours() + (t.end.getMinutes() ? 1 : 0)));
  const hours = Array.from(
    { length: endHour - startHour }, (_, i) => startHour + i);
  const now = new Date();
  const nowTop =
    ((now.getHours() - startHour) * 60 + now.getMinutes()) / 60 * HOUR_PX;
  const showNow = now.getHours() >= startHour && now.getHours() < endHour;

  // Greedy column assignment so overlapping events sit side by side.
  const columns: typeof timed[] = [];
  const placed = timed.map((item) => {
    let column = columns.findIndex(
      (col) => col[col.length - 1].end.getTime() <= item.start.getTime());
    if (column === -1) {
      columns.push([]);
      column = columns.length - 1;
    }
    columns[column].push(item);
    return { ...item, column };
  });
  const columnCount = Math.max(1, columns.length);

  return (
    <article className="card">
      <h2>Timetable</h2>
      {allDay.length > 0 && (
        <p className="all-day">
          {allDay.map((e) => e.summary ?? "(no title)").join(" · ")}
        </p>
      )}
      <div className="timetable" style={{ height: hours.length * HOUR_PX }}>
        {hours.map((hour) => (
          <div
            key={hour}
            className="hour-row"
            style={{ top: (hour - startHour) * HOUR_PX, height: HOUR_PX }}
          >
            <span className="hour-label">
              {String(hour).padStart(2, "0")}:00
            </span>
          </div>
        ))}
        {showNow && <div className="now-line" style={{ top: nowTop }} />}
        {placed.map(({ event, start, end, column }) => {
          const top =
            ((start.getHours() - startHour) * 60 + start.getMinutes())
            / 60 * HOUR_PX;
          const height = Math.max(
            22, (end.getTime() - start.getTime()) / 3_600_000 * HOUR_PX);
          const width = `calc((100% - 3.5rem) / ${columnCount})`;
          return (
            <div
              key={event.event_id}
              className="timetable-event"
              style={{
                top, height, width,
                left: `calc(3.5rem + (100% - 3.5rem) / ${columnCount} * ${column})`,
              }}
              title={`${formatTime(event.start_utc, timezone)} ${event.summary ?? ""}`}
            >
              <strong>{event.summary ?? "(no title)"}</strong>
              <span>{formatTime(event.start_utc, timezone)}</span>
            </div>
          );
        })}
      </div>
    </article>
  );
}

const INBOX_EMPTY_STATES: Record<string, { title: string; body: string }> = {
  not_connected: {
    title: "Google not connected",
    body: "Run `aboard connectors connect google` to link your inbox.",
  },
  never_synced: {
    title: "Connected, never synced",
    body: "Run `aboard connectors sync gmail` for the first sync.",
  },
  api_unreachable: EMPTY_STATES.api_unreachable,
  empty: {
    title: "Inbox clear 🎉",
    body: "No highlights right now.",
  },
};

export function InboxWidget({
  messages, status,
}: { messages: InboxMessage[]; status: InboxStatus }) {
  const unread = messages.filter((m) => m.unread).length;
  return (
    <article className="card">
      <h2>
        Inbox highlights
        {unread > 0 && <span className="badge">{unread} unread</span>}
      </h2>
      {messages.length === 0 ? (
        <div className="empty">
          <p className="empty-title">
            {(INBOX_EMPTY_STATES[status] ?? INBOX_EMPTY_STATES.empty).title}
          </p>
          <p>{(INBOX_EMPTY_STATES[status] ?? INBOX_EMPTY_STATES.empty).body}</p>
        </div>
      ) : (
        <ul className="inbox-list">
          {messages.map((message) => (
            <li key={message.message_id} className={message.unread ? "unread" : ""}>
              <div className="inbox-head">
                <span className="inbox-sender">
                  {message.unread ? "● " : ""}{senderName(message.sender)}
                </span>
                <span className="inbox-time">
                  {relativeTime(message.internal_date_ms)}
                </span>
              </div>
              <div className="inbox-subject">
                {message.subject ?? "(no subject)"}
                {message.important ? <span className="badge">important</span> : null}
              </div>
              {message.snippet && (
                <p className="inbox-snippet">{message.snippet}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}


export function BriefingWidget({ payload }: { payload: BriefingPayload }) {
  const { briefing, status } = payload;
  return (
    <article className="card">
      <h2>Latest updates</h2>
      {briefing ? (
        <>
          <p className="briefing-title">{briefing.title}</p>
          <pre className="briefing-body">{briefing.body}</pre>
        </>
      ) : (
        <div className="empty">
          <p className="empty-title">
            {status === "api_unreachable"
              ? "Daemon unreachable"
              : "No briefing yet"}
          </p>
          <p>
            {status === "api_unreachable"
              ? "Start the Aboard API, or set NEXT_PUBLIC_ABOARD_DEMO=1 to preview."
              : "The daily briefing runs at 08:00 local, or run `aboard briefing` now."}
          </p>
        </div>
      )}
    </article>
  );
}
