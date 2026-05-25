"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getAccessToken } from "@/lib/auth";
import {
  buildWebSocketUrl,
  createSession,
  fetchHistory,
  type ChatHistoryMessage,
} from "@/services/chatService";
import { useChatStore } from "./chatStore";

export type ChatRole = "user" | "assistant";

export interface ChatBubble {
  id: string;
  role: ChatRole;
  content: string;
  intent?: string;
  streaming?: boolean;
}

export interface UseChatWebSocketResult {
  messages: ChatBubble[];
  send: (text: string) => void;
  isStreaming: boolean;
  isConnected: boolean;
  error: string | null;
  reconnect: () => void;
  sessionId: string | null;
}

const RECONNECT_DELAY_MS = 2000;
const WS_CONNECTING = 0;
const WS_OPEN = 1;
const IS_DEV = process.env.NODE_ENV !== "production";

function newId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

/**
 * useChatWebSocket — manages the lifecycle of a chat session:
 *
 *  1. Ensures a session exists (POST /sessions).
 *  2. Connects the WebSocket with ?token=<jwt>.
 *  3. Streams server tokens into the active assistant bubble.
 *  4. Handles reconnect and exposes a stable send() function.
 */
export function useChatWebSocket(autoConnect: boolean = true): UseChatWebSocketResult {
  const [messages, setMessages] = useState<ChatBubble[]>([]);
  const [isStreaming, setStreaming] = useState(false);
  const [isConnected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const locale = useChatStore((s) => s.locale);
  const localeRef = useRef(locale);

  useEffect(() => {
    localeRef.current = locale;
  }, [locale]);

  const wsRef = useRef<WebSocket | null>(null);
  const connectionId = useRef(0);
  const isOpening = useRef(false);
  const sessionIdRef = useRef<string | null>(null);
  const activeAssistantId = useRef<string | null>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const shouldReconnect = useRef<boolean>(autoConnect);

  useEffect(() => {
    sessionIdRef.current = sessionId;
  }, [sessionId]);

  const appendStreamTokens = useCallback((tokens: string) => {
    const id = activeAssistantId.current;
    if (!id) return;
    setMessages((prev) =>
      prev.map((m) => (m.id === id ? { ...m, content: m.content + tokens } : m)),
    );
  }, []);

  const finalizeStream = useCallback((intent: string) => {
    const id = activeAssistantId.current;
    activeAssistantId.current = null;
    if (!id) return;
    setMessages((prev) =>
      prev.map((m) => (m.id === id ? { ...m, intent, streaming: false } : m)),
    );
    setStreaming(false);
  }, []);

  const connect = useCallback(async () => {
    const currentSocket = wsRef.current;
    if (
      isOpening.current ||
      currentSocket?.readyState === WS_CONNECTING ||
      currentSocket?.readyState === WS_OPEN
    ) {
      return;
    }

    const token = getAccessToken();
    if (!token) {
      setError("Bạn cần đăng nhập để sử dụng chat");
      return;
    }

    if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
    reconnectTimer.current = null;

    const currentConnectionId = connectionId.current + 1;
    connectionId.current = currentConnectionId;
    if (currentSocket) {
      wsRef.current = null;
      currentSocket.close();
    }

    const isCurrentOpening = () => connectionId.current === currentConnectionId;

    isOpening.current = true;
    try {
      let sid = sessionIdRef.current;
      if (!sid) {
        if (IS_DEV) {
          console.debug("[useChatWebSocket] creating chat session", {
            locale: localeRef.current,
          });
        }
        const created = await createSession(token, localeRef.current);
        if (!isCurrentOpening()) {
          isOpening.current = false;
          return;
        }
        sid = created.session_id;
        setSessionId(sid);
        sessionIdRef.current = sid;
        if (IS_DEV) {
          console.debug("[useChatWebSocket] session created", {
            sessionId: sid,
            createdAt: created.created_at,
          });
        }
        try {
          const history = await fetchHistory(token, sid);
          if (!isCurrentOpening()) {
            isOpening.current = false;
            return;
          }
          if (IS_DEV) {
            console.debug("[useChatWebSocket] history loaded", {
              sessionId: sid,
              historyCount: history.length,
            });
          }
          if (history.length > 0) {
            const seeded: ChatBubble[] = history.map((h: ChatHistoryMessage) => ({
              id: newId(),
              role: h.role,
              content: h.content,
              intent: h.intent ?? undefined,
            }));
            setMessages(seeded);
          }
        } catch (historyErr) {
          // History is optional, but keep debug signal for incident diagnosis.
          if (IS_DEV) {
            console.warn("[useChatWebSocket] history load failed", {
              sessionId: sid,
              error: historyErr instanceof Error ? historyErr.message : String(historyErr),
            });
          }
        }
      }

      if (!isCurrentOpening()) {
        isOpening.current = false;
        return;
      }
      const url = buildWebSocketUrl(sid, token);
      if (IS_DEV) {
        console.debug("[useChatWebSocket] opening websocket", { sessionId: sid, url });
      }
      const ws = new WebSocket(url);
      wsRef.current = ws;
      isOpening.current = false;

      const isCurrentSocket = () =>
        wsRef.current === ws && connectionId.current === currentConnectionId;

      const clearStreamingState = () => {
        activeAssistantId.current = null;
        setStreaming(false);
        setMessages((prev) =>
          prev.map((m) => (m.streaming ? { ...m, streaming: false } : m)),
        );
      };

      ws.onopen = () => {
        if (!isCurrentSocket()) return;
        setConnected(true);
        setError(null);
      };

      ws.onmessage = (event) => {
        if (!isCurrentSocket()) return;
        try {
          const msg = JSON.parse(event.data) as Record<string, unknown>;
          const type = msg.type as string;
          if (type === "auth_ok") {
            return;
          }
          if (type === "stream") {
            appendStreamTokens(String(msg.tokens ?? ""));
          } else if (type === "stream_end" || type === "done") {
            finalizeStream(String(msg.intent ?? "unknown"));
          } else if (type === "error") {
            const errorText = String(msg.tokens ?? "error");
            if (IS_DEV) {
              console.error("[useChatWebSocket] server error message", {
                type,
                errorText,
                raw: msg,
              });
            }
            if (errorText.includes("another active session detected")) {
              // Stop reconnect loop on explicit single-session policy conflict.
              shouldReconnect.current = false;
            }
            setError(errorText);
            clearStreamingState();
          }
        } catch {
          clearStreamingState();
          setError("Không thể xử lý phản hồi từ máy chủ");
        }
      };

      ws.onclose = (closeEvent) => {
        if (!isCurrentSocket()) return;
        wsRef.current = null;
        const closeCode = typeof closeEvent?.code === "number" ? closeEvent.code : 1006;
        const willReconnect = shouldReconnect.current && closeCode !== 1008;
        if (IS_DEV) {
          console.warn("[useChatWebSocket] websocket closed", {
            code: closeCode,
            reason: String(closeEvent?.reason ?? ""),
            wasClean: Boolean(closeEvent?.wasClean),
            willReconnect,
          });
        }
        setConnected(false);
        clearStreamingState();
        if (willReconnect) {
          if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
          reconnectTimer.current = setTimeout(() => connect(), RECONNECT_DELAY_MS);
        }
      };

      ws.onerror = () => {
        if (!isCurrentSocket()) return;
        if (IS_DEV) {
          console.error("[useChatWebSocket] websocket error", { sessionId: sid });
        }
        clearStreamingState();
        setError("Mất kết nối tới máy chủ chat");
      };
    } catch (err) {
      if (!isCurrentOpening()) return;
      isOpening.current = false;
      if (IS_DEV) {
        console.error("[useChatWebSocket] connect failed", {
          error: err instanceof Error ? err.message : String(err),
        });
      }
      setError(err instanceof Error ? err.message : "Lỗi không xác định");
    }
  }, [appendStreamTokens, finalizeStream]);

  const send = useCallback(
    (text: string) => {
      if (activeAssistantId.current !== null) return;
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WS_OPEN) {
        setError("Chưa sẵn sàng — đang kết nối lại...");
        return;
      }
      const trimmed = text.trim();
      if (!trimmed) return;

      const userBubble: ChatBubble = { id: newId(), role: "user", content: trimmed };
      const assistantBubble: ChatBubble = {
        id: newId(),
        role: "assistant",
        content: "",
        streaming: true,
      };
      activeAssistantId.current = assistantBubble.id;
      setMessages((prev) => [...prev, userBubble, assistantBubble]);
      setStreaming(true);
      ws.send(JSON.stringify({ message: trimmed, locale: localeRef.current }));
    },
    [],
  );

  const reconnect = useCallback(() => {
    shouldReconnect.current = true;
    if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
    reconnectTimer.current = null;
    if (isOpening.current) {
      connectionId.current += 1;
      isOpening.current = false;
    }
    if (wsRef.current) {
      wsRef.current.close();
    } else {
      void connect();
    }
  }, [connect]);

  useEffect(() => {
    if (autoConnect) {
      shouldReconnect.current = true;
      void connect();
    }
    return () => {
      shouldReconnect.current = false;
      connectionId.current += 1;
      isOpening.current = false;
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
      reconnectTimer.current = null;
      wsRef.current?.close();
      wsRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoConnect]);

  return { messages, send, isStreaming, isConnected, error, reconnect, sessionId };
}
