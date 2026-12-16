/** Dashboard memory widget data (issue #27). */

export interface MemoryFact {
  text: string;
  date: string | null;
}

export interface MemoryPayload {
  facts: MemoryFact[];
  status: "ok" | "api_unreachable" | "demo";
}

const API_URL = process.env.ABOARD_API_URL ?? "http://localhost:8000";

export async function fetchMemory(): Promise<MemoryPayload> {
  if (process.env.NEXT_PUBLIC_ABOARD_DEMO === "1") {
    return {
      status: "demo",
      facts: [
        { text: "Prefers morning briefings at 08:00", date: "2026-12-16" },
        { text: "Demo mode — real facts live in ~/.aboard/MEMORY.md", date: null },
      ],
    };
  }
  try {
    const response = await fetch(`${API_URL}/api/memory`, {
      cache: "no-store",
    });
    if (!response.ok) throw new Error(`API ${response.status}`);
    const data = (await response.json()) as { facts: MemoryFact[] };
    return { facts: data.facts, status: "ok" };
  } catch {
    return { facts: [], status: "api_unreachable" };
  }
}
