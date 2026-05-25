/**
 * Chat service — talks to the ai-worker (port 8001) for session management.
 *
 * Uses the platform fetch API directly so this code can also run inside
 * unit tests without dragging the full Axios client in. The base URL is
 * configurable via NEXT_PUBLIC_CHAT_API_URL / NEXT_PUBLIC_CHAT_WS_URL.
 */

const DEFAULT_HTTP_BASE = "http://localhost:8001/api/v1/student-chat";
const DEFAULT_WS_BASE = "ws://localhost:8001/api/v1/student-chat";
const IS_DEV = process.env.NODE_ENV !== "production";

export interface CreateSessionResponse {
  session_id: string;
  locale: string;
  created_at: string;
}

export interface ChatHistoryMessage {
  role: "user" | "assistant";
  content: string;
  intent?: string | null;
  ts?: string | null;
}

interface HttpDebugContext {
  action: "createSession" | "fetchHistory";
  url: string;
  status: number;
  statusText: string;
  requestId: string | null;
  responseBody: string;
}

async function buildHttpError(context: {
  action: HttpDebugContext["action"];
  url: string;
  response: Response;
}): Promise<Error> {
  const { action, url, response } = context;
  const responseBody = await response.text();
  const requestId =
    response.headers.get("x-request-id") ||
    response.headers.get("x-correlation-id");

  const debug: HttpDebugContext = {
    action,
    url,
    status: response.status,
    statusText: response.statusText,
    requestId,
    responseBody,
  };

  // Keep verbose diagnostics in development only to avoid leaking payloads.
  if (IS_DEV) {
    console.error("[chatService] HTTP error", debug);
  }

  return new Error(
    `[${action}] ${response.status} ${response.statusText} @ ${url}`
      + ` | requestId=${requestId ?? "n/a"}`
      + ` | body=${responseBody || "<empty>"}`,
  );
}

function getHttpBase(): string {
  return process.env.NEXT_PUBLIC_CHAT_API_URL || DEFAULT_HTTP_BASE;
}

function getWsBase(): string {
  return process.env.NEXT_PUBLIC_CHAT_WS_URL || DEFAULT_WS_BASE;
}

export async function createSession(token: string, locale: "vi" | "en" = "vi"): Promise<CreateSessionResponse> {
  const url = `${getHttpBase()}/sessions`;
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ locale }),
  });

  if (!response.ok) {
    throw await buildHttpError({
      action: "createSession",
      url,
      response,
    });
  }

  return (await response.json()) as CreateSessionResponse;
}

export async function fetchHistory(token: string, sessionId: string): Promise<ChatHistoryMessage[]> {
  const url = `${getHttpBase()}/sessions/${encodeURIComponent(sessionId)}/history`;
  const response = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` },
  });

  if (!response.ok) {
    throw await buildHttpError({
      action: "fetchHistory",
      url,
      response,
    });
  }

  return (await response.json()) as ChatHistoryMessage[];
}

export function buildWebSocketUrl(sessionId: string, token: string): string {
  const base = getWsBase().replace(/\/$/, "");
  const encodedSession = encodeURIComponent(sessionId);
  const encodedToken = encodeURIComponent(token);
  return `${base}/ws/${encodedSession}?token=${encodedToken}`;
}
