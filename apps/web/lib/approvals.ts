/** Pending approvals for the dashboard widget (issue #9). */

export interface Approval {
  id: number;
  tool_name: string;
  description: string;
  status: string;
  created_utc: string;
}

export interface ApprovalsPayload {
  approvals: Approval[];
  status: "ok" | "api_unreachable" | "demo";
}

const API_URL = process.env.ABOARD_API_URL ?? "http://localhost:8000";

export async function fetchApprovals(): Promise<ApprovalsPayload> {
  if (process.env.NEXT_PUBLIC_ABOARD_DEMO === "1") {
    return {
      status: "demo",
      approvals: [{
        id: 1, tool_name: "gmail.send", status: "pending",
        description: "Send email to friend@example.com: 'Demo: hello'",
        created_utc: new Date().toISOString(),
      }],
    };
  }
  try {
    const response = await fetch(`${API_URL}/api/approvals`, {
      cache: "no-store",
    });
    if (!response.ok) throw new Error(`API ${response.status}`);
    const data = (await response.json()) as { approvals: Approval[] };
    return { approvals: data.approvals, status: "ok" };
  } catch {
    return { approvals: [], status: "api_unreachable" };
  }
}
