/**
 * adminChat.ts — API client for the Admin/Staff chatbot.
 *
 * Communicates with the ai-worker service (port 8001) using the admin
 * chat endpoints. Provides both REST functions and a WebSocket factory.
 */

const DEFAULT_HTTP_BASE = "http://localhost:8001/api/v1/admin-chat";
const DEFAULT_WS_BASE = "ws://localhost:8001/api/v1/admin-chat";

function getHttpBase(): string {
  return process.env.NEXT_PUBLIC_ADMIN_CHAT_API_URL ?? DEFAULT_HTTP_BASE;
}

function getWsBase(): string {
  return process.env.NEXT_PUBLIC_ADMIN_CHAT_WS_URL ?? DEFAULT_WS_BASE;
}

export class AdminChatApiError extends Error {
  status: number;
  errorCode: string;
  detail?: unknown;

  constructor(message: string, status: number, errorCode: string, detail?: unknown) {
    super(message);
    this.name = "AdminChatApiError";
    this.status = status;
    this.errorCode = errorCode;
    this.detail = detail;
  }
}

type ErrorBody = {
  detail?: unknown;
  message?: string;
  error_code?: string;
};

async function parseErrorBody(response: Response): Promise<ErrorBody> {
  try {
    return (await response.json()) as ErrorBody;
  } catch {
    return {};
  }
}

function buildAdminChatError(status: number, body: ErrorBody): AdminChatApiError {
  const detailText =
    typeof body.detail === "string"
      ? body.detail
      : typeof body.message === "string"
        ? body.message
        : "";

  if (status === 401) {
    const expired = detailText.toLowerCase().includes("expired");
    return new AdminChatApiError(
      expired
        ? "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
        : "Không xác thực được phiên đăng nhập. Vui lòng đăng nhập lại.",
      status,
      expired ? "TOKEN_EXPIRED" : "UNAUTHORIZED",
      body.detail,
    );
  }
  if (status === 403) {
    return new AdminChatApiError(
      detailText || "Bạn không có quyền sử dụng trợ lý quản trị.",
      status,
      "FORBIDDEN",
      body.detail,
    );
  }
  if (status === 429) {
    return new AdminChatApiError(
      detailText || "Bạn đang gửi quá nhanh. Vui lòng thử lại sau.",
      status,
      "RATE_LIMITED",
      body.detail,
    );
  }
  if (status === 503) {
    return new AdminChatApiError(
      detailText || "Dịch vụ chatbot tạm thời không khả dụng.",
      status,
      "SERVICE_UNAVAILABLE",
      body.detail,
    );
  }

  return new AdminChatApiError(
    detailText || `Yêu cầu chatbot thất bại (HTTP ${status}).`,
    status,
    body.error_code || "ADMIN_CHAT_HTTP_ERROR",
    body.detail,
  );
}

// ── Types ─────────────────────────────────────────────────────────────────────

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  intent?: string | null;
  ts?: string | null;
}

export interface AdminChatRequest {
  session_id: string | null;
  message: string;
}

export interface AdminChatResponse {
  session_id: string;
  reply: string;         // mapped from backend's `answer`
  answer?: string;       // raw backend field
  requires_confirmation: boolean;
  is_write_action?: boolean;
  confirmation_payload: Record<string, unknown> | null;
}

interface RawAdminChatResponse {
  answer?: string;
  reply?: string;
  session_id: string;
  is_write_action?: boolean;
  requires_confirmation?: boolean;
  confirmation_payload?: Record<string, unknown> | null;
}

function normalizeChatResponse(raw: RawAdminChatResponse): AdminChatResponse {
  return {
    session_id: raw.session_id,
    reply: raw.answer ?? raw.reply ?? "",
    requires_confirmation: raw.requires_confirmation ?? raw.is_write_action ?? false,
    is_write_action: raw.is_write_action,
    confirmation_payload: raw.confirmation_payload ?? null,
  };
}

// ── REST helpers ──────────────────────────────────────────────────────────────

/**
 * Creates a new admin chat session and returns the session ID.
 */
export async function createChatSession(): Promise<{ session_id: string }> {
  const { getAccessToken } = await import("@/lib/auth");
  const token = getAccessToken();

  const response = await fetch(`${getHttpBase()}/sessions`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({}),
  });

  if (!response.ok) {
    const body = await parseErrorBody(response);
    const err = buildAdminChatError(response.status, body);
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("auth:unauthorized"));
    }
    throw err;
  }

  return (await response.json()) as { session_id: string };
}

/**
 * Sends a message to the admin chatbot and returns the full response.
 * Used as the REST fallback when WebSocket is unavailable.
 */
export async function sendMessage(req: AdminChatRequest): Promise<AdminChatResponse> {
  const { getAccessToken } = await import("@/lib/auth");
  const token = getAccessToken();

  const response = await fetch(`${getHttpBase()}/message`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(req),
  });

  if (!response.ok) {
    const body = await parseErrorBody(response);
    const err = buildAdminChatError(response.status, body);
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("auth:unauthorized"));
    }
    throw err;
  }

  const raw = (await response.json()) as RawAdminChatResponse;
  return normalizeChatResponse(raw);
}

/**
 * Resumes a pending write action through the dedicated confirmation endpoint.
 */
export async function confirmAction(
  sessionId: string,
  approved: boolean,
): Promise<AdminChatResponse> {
  const { getAccessToken } = await import("@/lib/auth");
  const token = getAccessToken();

  const response = await fetch(
    `${getHttpBase()}/sessions/${encodeURIComponent(sessionId)}/confirm`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ approved }),
    },
  );

  if (!response.ok) {
    const body = await parseErrorBody(response);
    const err = buildAdminChatError(response.status, body);
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("auth:unauthorized"));
    }
    throw err;
  }

  const raw = (await response.json()) as RawAdminChatResponse;
  return normalizeChatResponse(raw);
}

/**
 * Fetches the message history for a session.
 */
export async function getChatHistory(sessionId: string): Promise<ChatMessage[]> {
  const { getAccessToken } = await import("@/lib/auth");
  const token = getAccessToken();

  const response = await fetch(
    `${getHttpBase()}/sessions/${encodeURIComponent(sessionId)}/history`,
    {
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    },
  );

  if (!response.ok) {
    const body = await parseErrorBody(response);
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("auth:unauthorized"));
    }
    throw buildAdminChatError(response.status, body);
  }

  return (await response.json()) as ChatMessage[];
}

/**
 * Creates a WebSocket connection for streaming admin chat responses.
 */
export function createChatWebSocket(sessionId: string): WebSocket {
  const base = getWsBase().replace(/\/$/, "");
  const url = `${base}/ws/${encodeURIComponent(sessionId)}`;
  return new WebSocket(url);
}
