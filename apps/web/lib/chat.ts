/** Dashboard chat history (issue #21). */

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatPayload {
  messages: ChatMessage[];
  status: "ok" | "api_unreachable" | "demo";
}

const API_URL = process.env.ABOARD_API_URL ?? "http://localhost:8000";

export async function fetchChatHistory(): Promise<ChatPayload> {
  if (process.env.NEXT_PUBLIC_ABOARD_DEMO === "1") {
    return {
      status: "demo",
      messages: [
        { role: "user", content: "What's on tomorrow?" },
        {
          role: "assistant",
          content:
            "Demo mode — connect a provider (ABOARD_PROVIDER + ABOARD_MODEL) " +
            "and I'll answer from your real calendar and inbox.",
        },
      ],
    };
  }
  try {
    const response = await fetch(`${API_URL}/api/chat/history`, {
      cache: "no-store",
    });
    if (!response.ok) throw new Error(`API ${response.status}`);
    const data = (await response.json()) as { messages: ChatMessage[] };
    return { messages: data.messages, status: "ok" };
  } catch {
    return { messages: [], status: "api_unreachable" };
  }
}
