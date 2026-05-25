import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// ---- Module mocks ----------------------------------------------------------

vi.mock("@/lib/auth", () => ({
  getAccessToken: () => "test.jwt.token",
}));

vi.mock("@/services/chatService", () => ({
  createSession: vi.fn(async () => ({
    session_id: "sess-1",
    locale: "vi",
    created_at: new Date().toISOString(),
  })),
  fetchHistory: vi.fn(async () => []),
  buildWebSocketUrl: (sid: string, token: string) => `ws://test/${sid}?token=${token}`,
}));

// ---- MockWebSocket --------------------------------------------------------

class MockWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSED = 3;
  static instances: MockWebSocket[] = [];

  readyState = 0;
  onopen: ((ev: unknown) => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onclose: ((ev: unknown) => void) | null = null;
  onerror: ((ev: unknown) => void) | null = null;
  sent: string[] = [];

  constructor(public url: string) {
    MockWebSocket.instances.push(this);
    queueMicrotask(() => {
      this.readyState = MockWebSocket.OPEN;
      this.onopen?.(null);
    });
  }

  send(data: string) {
    this.sent.push(data);
  }

  close() {
    this.readyState = MockWebSocket.CLOSED;
    this.onclose?.(null);
  }

  emit(message: unknown) {
    this.onmessage?.({ data: JSON.stringify(message) });
  }
}

describe("useChatWebSocket", () => {
  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.stubGlobal("WebSocket", MockWebSocket);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
  });

  it("creates a session and connects the WebSocket", async () => {
    const { useChatWebSocket } = await import("../useChatWebSocket");
    const { result } = renderHook(() => useChatWebSocket(true));

    await waitFor(() => {
      expect(MockWebSocket.instances.length).toBeGreaterThan(0);
    });
    await waitFor(() => {
      expect(result.current.isConnected).toBe(true);
    });
    expect(result.current.sessionId).toBe("sess-1");
  });

  it("sends a message via the underlying WebSocket once connected", async () => {
    const { useChatWebSocket } = await import("../useChatWebSocket");
    const { result } = renderHook(() => useChatWebSocket(true));

    await waitFor(() => expect(result.current.isConnected).toBe(true));

    act(() => {
      result.current.send("Xin chào");
    });

    await waitFor(() => {
      expect(result.current.messages).toHaveLength(2);
    });
    expect(result.current.messages[0].role).toBe("user");
    expect(result.current.messages[0].content).toBe("Xin chào");
    expect(result.current.messages[1].role).toBe("assistant");
    expect(result.current.messages[1].streaming).toBe(true);

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1];
    expect(ws.sent).toHaveLength(1);
    const payload = JSON.parse(ws.sent[0]);
    expect(payload.message).toBe("Xin chào");
  });

  it("ignores empty messages on send", async () => {
    const { useChatWebSocket } = await import("../useChatWebSocket");
    const { result } = renderHook(() => useChatWebSocket(true));

    await waitFor(() => expect(result.current.isConnected).toBe(true));

    act(() => {
      result.current.send("   ");
    });
    expect(result.current.messages).toHaveLength(0);
  });

  it("reports errors from the server as error state", async () => {
    const { useChatWebSocket } = await import("../useChatWebSocket");
    const { result } = renderHook(() => useChatWebSocket(true));
    await waitFor(() => expect(result.current.isConnected).toBe(true));

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1];
    act(() => {
      ws.emit({ type: "error", tokens: "rate limited", intent: "rate_limit" });
    });

    await waitFor(() => expect(result.current.error).toBe("rate limited"));
  });

  it("finalizes streaming when server sends done", async () => {
    const { useChatWebSocket } = await import("../useChatWebSocket");
    const { result } = renderHook(() => useChatWebSocket(true));
    await waitFor(() => expect(result.current.isConnected).toBe(true));

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1];

    act(() => {
      result.current.send("hello");
    });
    await waitFor(() => expect(result.current.isStreaming).toBe(true));

    act(() => {
      ws.emit({ type: "stream", tokens: "xin chao " });
      ws.emit({ type: "done", intent: "query" });
    });

    await waitFor(() => expect(result.current.isStreaming).toBe(false));
    expect(result.current.messages[1].streaming).toBe(false);
    expect(result.current.messages[1].intent).toBe("query");
  });

  it("clears streaming bubble state when websocket closes", async () => {
    const { useChatWebSocket } = await import("../useChatWebSocket");
    const { result } = renderHook(() => useChatWebSocket(true));
    await waitFor(() => expect(result.current.isConnected).toBe(true));

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1];

    act(() => {
      result.current.send("help");
    });
    await waitFor(() => expect(result.current.isStreaming).toBe(true));
    expect(result.current.messages[1].streaming).toBe(true);

    act(() => {
      ws.onclose?.({ code: 1008, reason: "policy", wasClean: true });
    });

    await waitFor(() => expect(result.current.isStreaming).toBe(false));
    expect(result.current.messages[1].streaming).toBe(false);
  });

  it("ignores stream events from stale WebSocket instances", async () => {
    const { useChatWebSocket } = await import("../useChatWebSocket");
    const { result } = renderHook(() => useChatWebSocket(true));

    await waitFor(() => expect(result.current.isConnected).toBe(true));
    const staleWs = MockWebSocket.instances[MockWebSocket.instances.length - 1];

    act(() => {
      result.current.send("Tin mới");
    });
    await waitFor(() => expect(result.current.messages).toHaveLength(2));

    act(() => {
      result.current.reconnect();
      staleWs.emit({ type: "stream", tokens: "stale" });
    });

    expect(result.current.messages[1].content).toBe("");
  });

  it("surfaces auth error when no token is available", async () => {
    vi.resetModules();
    vi.doMock("@/lib/auth", () => ({ getAccessToken: () => null }));
    const { useChatWebSocket } = await import("../useChatWebSocket");

    const { result } = renderHook(() => useChatWebSocket(true));
    await waitFor(() => {
      expect(result.current.error).toMatch(/đăng nhập/i);
    });
  });
});
