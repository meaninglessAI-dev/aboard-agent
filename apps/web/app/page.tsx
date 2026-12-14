const widgets = [
  { title: "Calendar", body: "Today's events will appear here (Google Calendar, v0.2)." },
  { title: "Timetable", body: "Your day at a glance, hour by hour." },
  { title: "Tasks", body: "What needs doing, and what the agent is handling." },
  { title: "Social stats", body: "Post views, likes, and latest updates (v0.3)." },
  { title: "Latest updates", body: "Briefings and follow-ups from your agent." },
  { title: "Approvals", body: "Actions waiting for your approval." },
];

export default function Home() {
  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: "2rem" }}>
      <h1>Aboard Agent</h1>
      <p>Get your life aboard. Your dashboard, your agent, any AI API.</p>
      <section
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))",
          gap: "1rem",
        }}
      >
        {widgets.map((widget) => (
          <article
            key={widget.title}
            style={{ border: "1px solid #ddd", borderRadius: 12, padding: "1rem" }}
          >
            <h2>{widget.title}</h2>
            <p>{widget.body}</p>
          </article>
        ))}
      </section>
    </main>
  );
}
