import { fetchToday } from "../lib/calendar";
import { CalendarWidget, TimetableWidget } from "./components/widgets";

const placeholders = [
  { title: "Tasks", body: "What needs doing, and what the agent is handling." },
  { title: "Social stats", body: "Post views, likes, and latest updates (v0.3)." },
  { title: "Latest updates", body: "Briefings and follow-ups from your agent." },
  { title: "Approvals", body: "Actions waiting for your approval." },
];

export default async function Home() {
  const today = await fetchToday();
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
