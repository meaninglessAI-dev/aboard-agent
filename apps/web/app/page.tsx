import { fetchToday } from "../lib/calendar";
import { fetchApprovals } from "../lib/approvals";
import { fetchBriefing } from "../lib/briefing";
import { fetchHighlights } from "../lib/gmail";
import {
  BriefingWidget, CalendarWidget, InboxWidget, TimetableWidget,
} from "./components/widgets";
import { ApprovalsWidget } from "./components/approvals-widget";

const placeholders = [
  { title: "Tasks", body: "What needs doing, and what the agent is handling." },
  { title: "Social stats", body: "Post views, likes, and latest updates (v0.3)." },
];

export default async function Home() {
  const [today, inbox, briefing, approvals] = await Promise.all([
    fetchToday(), fetchHighlights(), fetchBriefing(), fetchApprovals(),
  ]);
  return (
    <main>
      <h1>Aboard Agent</h1>
      <p className="tagline">
        Get your life aboard. Your dashboard, your agent, any AI API.
        {today.status === "demo" && <span className="badge">demo data</span>}
      </p>
      <section className="grid">
        <CalendarWidget events={today.events} status={today.status} timezone={today.timezone} />
        <TimetableWidget events={today.events} status={today.status} timezone={today.timezone} />
        <InboxWidget messages={inbox.messages} status={inbox.status} />
        <BriefingWidget payload={briefing} />
        <ApprovalsWidget payload={approvals} />
        {placeholders.map((widget) => (
          <article key={widget.title} className="card">
            <h2>{widget.title}</h2>
            <p>{widget.body}</p>
          </article>
        ))}
      </section>
    </main>
  );
}
