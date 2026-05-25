"use client";

/**
 * adminChatStore — Zustand store for the Admin/Staff chatbot widget.
 *
 * Manages session lifecycle, message history, WebSocket streaming,
 * and the confirmation flow for destructive admin actions.
 */

import { create, type StoreApi } from "zustand";
import {
  confirmAction as confirmRestAction,
  createChatSession,
  sendMessage as sendRestMessage,
  getChatHistory,
  createChatWebSocket,
  type AdminChatResponse,
  type ChatMessage,
} from "@/services/adminChat";
import { getAccessToken } from "@/lib/auth";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface ChatBubble {
  id: string;
  role: "user" | "assistant";
  content: string;
  streaming?: boolean;
  failed?: boolean;
}

export interface PendingConfirmation {
  payload: Record<string, unknown>;
  reply: string;
}

interface AdminChatState {
  sessionId: string | null;
  messages: ChatBubble[];
  isOpen: boolean;
  isLoading: boolean;
  error: string | null;
  pendingConfirmation: PendingConfirmation | null;
  unreadCount: number;
  lastUserPrompt: string | null;
}

interface AdminChatActions {
  openChat: () => void;
  closeChat: () => void;
  sendMessage: (text: string) => Promise<void>;
  retryLastMessage: () => Promise<void>;
  cancelTurn: () => void;
  confirmAction: (confirmed: boolean) => Promise<void>;
  clearError: () => void;
  reset: () => void;
  _initSession: () => Promise<void>;
  _setMessages: (updater: (prev: ChatBubble[]) => ChatBubble[]) => void;
}

export type AdminChatStore = AdminChatState & AdminChatActions;

// ── Internal helpers ──────────────────────────────────────────────────────────

let wsRef: WebSocket | null = null;
let connectionId = 0;
let activeAssistantId: string | null = null;
let activeTurnId: string | null = null;
let turnTimeoutId: ReturnType<typeof setTimeout> | null = null;

const TURN_TIMEOUT_MS = 50_000;
const WS_CONNECTING = 0;
const WS_OPEN = 1;

function newId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function toChatErrorMessage(error: unknown, fallback: string): string {
  const status =
    typeof error === "object" &&
    error !== null &&
    "status" in error &&
    typeof (error as { status?: unknown }).status === "number"
      ? (error as { status: number }).status
      : undefined;

  if (typeof status === "number") {
    if (status === 401) {
      if (error instanceof Error && error.message.trim()) {
        return error.message;
      }
      return "Không xác thực được phiên đăng nhập. Vui lòng đăng nhập lại.";
    }
    if (status === 403) {
      return "Bạn không có quyền sử dụng Trợ lý quản trị.";
    }
    if (status === 429) {
      return "Bạn đang thao tác quá nhanh. Vui lòng thử lại sau ít giây.";
    }
    if (status === 503) {
      return "Trợ lý quản trị đang tạm thời không khả dụng. Vui lòng thử lại sau ít phút.";
    }
  }

  if (error instanceof Error && error.message.trim()) {
    return error.message;
  }
  return fallback;
}

function maybeTriggerUnauthorizedFromWs(detail: string): void {
  if (typeof window === "undefined") return;
  const normalized = detail.toLowerCase();
  if (
    normalized === "invalid token" ||
    normalized.startsWith("invalid token:") ||
    normalized === "missing bearer token"
  ) {
    window.dispatchEvent(new CustomEvent("auth:unauthorized"));
  }
}

function clearTurnTimeout(): void {
  if (!turnTimeoutId) return;
  clearTimeout(turnTimeoutId);
  turnTimeoutId = null;
}

function isActiveTurn(turnId: string): boolean {
  return activeTurnId === turnId;
}

function finishActiveTurn(set: SetFn, turnId: string): boolean {
  if (!isActiveTurn(turnId)) return false;
  activeTurnId = null;
  clearTurnTimeout();
  set({ isLoading: false });
  return true;
}

function failActiveTurn(set: SetFn, message: string): void {
  const id = activeAssistantId;
  const content = message;
  activeAssistantId = null;
  activeTurnId = null;
  clearTurnTimeout();
  set((state: AdminChatState) => ({
    ...state,
    isLoading: false,
    pendingConfirmation: null,
    error: message,
    messages: id
      ? state.messages.map((m) =>
          m.id === id
            ? { ...m, content: m.content || content, streaming: false, failed: true }
            : m,
        )
      : [
          ...state.messages,
          { id: newId(), role: "assistant", content, failed: true },
        ],
  }));
}

function startTurnTimeout(set: SetFn, turnId: string): void {
  clearTurnTimeout();
  turnTimeoutId = setTimeout(() => {
    if (!isActiveTurn(turnId)) return;
    failActiveTurn(
      set,
      "Yêu cầu xử lý quá lâu. Vui lòng thử lại hoặc hủy lượt hiện tại.",
    );
  }, TURN_TIMEOUT_MS);
}

function clearStreamingState(set: SetFn): void {
  const id = activeAssistantId;
  activeAssistantId = null;
  activeTurnId = null;
  clearTurnTimeout();
  set((state: AdminChatState) => ({
    ...state,
    isLoading: false,
    messages: id
      ? state.messages.map((m) =>
          m.id === id ? { ...m, streaming: false, failed: true } : m,
        )
      : state.messages,
  }));
}

function sendWsConfirmation(set: SetFn, approved: boolean, turnId: string): boolean {
  if (!wsRef || wsRef.readyState !== WebSocket.OPEN) return false;

  const assistantBubble: ChatBubble = {
    id: newId(),
    role: "assistant",
    content: "",
    streaming: true,
  };
  try {
    wsRef.send(JSON.stringify({ type: "confirmation", approved }));
  } catch {
    return false;
  }
  activeAssistantId = assistantBubble.id;
  set((state: AdminChatState) => ({
    messages: [...state.messages, assistantBubble],
    isLoading: true,
  }));
  startTurnTimeout(set, turnId);
  return true;
}

// ── Store ─────────────────────────────────────────────────────────────────────

export const useAdminChatStore = create<AdminChatStore>((set, get) => ({
  sessionId: null,
  messages: [],
  isOpen: false,
  isLoading: false,
  error: null,
  pendingConfirmation: null,
  unreadCount: 0,
  lastUserPrompt: null,

  openChat: () => {
    set({ isOpen: true, unreadCount: 0, error: null });
    void get()._initSession();
  },

  closeChat: () => {
    set({ isOpen: false });
  },

  clearError: () => set({ error: null }),

  reset: () => {
    const currentSocket = wsRef;
    connectionId += 1;
    wsRef = null;
    activeAssistantId = null;
    activeTurnId = null;
    clearTurnTimeout();
    currentSocket?.close();
    set({
      sessionId: null,
      messages: [],
      isOpen: false,
      isLoading: false,
      error: null,
      pendingConfirmation: null,
      unreadCount: 0,
      lastUserPrompt: null,
    });
  },

  cancelTurn: () => {
    if (get().pendingConfirmation) {
      void get().confirmAction(false);
      return;
    }
    failActiveTurn(set, "Lượt xử lý đã được hủy. Bạn có thể gửi yêu cầu mới.");
  },

  retryLastMessage: async () => {
    const lastUserPrompt = get().lastUserPrompt;
    if (!lastUserPrompt || get().isLoading) return;
    set({ error: null });
    await get().sendMessage(lastUserPrompt);
  },

  _setMessages: (updater) => {
    set((state) => ({ messages: updater(state.messages) }));
  },

  _initSession: async () => {
    const { sessionId } = get();
    if (sessionId) return; // already initialized

    try {
      const { session_id } = await createChatSession();
      set({ sessionId: session_id });

      try {
        const history = await getChatHistory(session_id);
        if (history.length > 0) {
          const bubbles: ChatBubble[] = history.map((h: ChatMessage) => ({
            id: newId(),
            role: h.role,
            content: h.content,
          }));
          set({ messages: bubbles });
        }
      } catch {
        // History is optional — silently ignore
      }

      // Attempt WebSocket connection
      if (getAccessToken()) {
        _connectWebSocket(session_id, set, get);
      }
    } catch (err) {
      set({
        error: toChatErrorMessage(err, "Không thể khởi tạo phiên chat."),
      });
    }
  },

  sendMessage: async (text: string) => {
    const { sessionId, isLoading } = get();
    if (isLoading || !text.trim()) return;

    const trimmed = text.trim();
    const turnId = newId();
    const userBubble: ChatBubble = { id: newId(), role: "user", content: trimmed };
    activeTurnId = turnId;
    activeAssistantId = null;

    set((state) => ({
      messages: [...state.messages, userBubble],
      error: null,
      pendingConfirmation: null,
      lastUserPrompt: trimmed,
    }));

    // Use WebSocket if open, else fall back to REST
    if (wsRef && wsRef.readyState === WebSocket.OPEN) {
      const assistantBubble: ChatBubble = {
        id: newId(),
        role: "assistant",
        content: "",
        streaming: true,
      };
      activeAssistantId = assistantBubble.id;
      set((state) => ({
        messages: [...state.messages, assistantBubble],
        isLoading: true,
      }));
      startTurnTimeout(set, turnId);
      wsRef.send(JSON.stringify({ message: trimmed, turn_id: turnId }));
      return;
    }

    // REST fallback
    set({ isLoading: true });
    startTurnTimeout(set, turnId);
    try {
      const response: AdminChatResponse = await sendRestMessage({
        session_id: sessionId,
        message: trimmed,
      });

      if (!finishActiveTurn(set, turnId)) return;

      if (!get().sessionId) {
        set({ sessionId: response.session_id });
      }

      if (response.requires_confirmation && response.confirmation_payload) {
        _showConfirmation(response, set);
      } else {
        const assistantBubble: ChatBubble = {
          id: newId(),
          role: "assistant",
          content: response.reply,
        };
        set((state) => ({
          messages: [...state.messages, assistantBubble],
          unreadCount: state.isOpen ? 0 : state.unreadCount + 1,
        }));
      }
    } catch (err) {
      if (!isActiveTurn(turnId)) return;
      failActiveTurn(
        set,
        toChatErrorMessage(err, "Xin lỗi, đã xảy ra lỗi khi xử lý yêu cầu. Vui lòng thử lại."),
      );
    }
  },

  confirmAction: async (confirmed: boolean) => {
    const { pendingConfirmation, sessionId } = get();
    if (!pendingConfirmation) return;

    set({ pendingConfirmation: null, error: null });

    if (!confirmed) {
      const wsTurnId = newId();
      activeTurnId = wsTurnId;
      if (sendWsConfirmation(set, false, wsTurnId)) {
        return;
      }
      activeTurnId = null;

      if (sessionId) {
        try {
          const turnId = newId();
          activeTurnId = turnId;
          set({ isLoading: true });
          startTurnTimeout(set, turnId);
          const response = await confirmRestAction(sessionId, false);
          if (!finishActiveTurn(set, turnId)) return;
          set((state) => ({
            messages: [
              ...state.messages,
              {
                id: newId(),
                role: "assistant",
                content: response.reply || "Thao tác đã được hủy.",
              },
            ],
          }));
          return;
        } catch (err) {
          failActiveTurn(
            set,
            toChatErrorMessage(err, "Không thể hủy thao tác. Vui lòng thử lại."),
          );
          return;
        }
      }

      set((state) => ({
        messages: [
          ...state.messages,
          { id: newId(), role: "assistant", content: "Thao tác đã được hủy." },
        ],
        isLoading: false,
      }));
      return;
    }

    const turnId = newId();
    activeTurnId = turnId;
    set({ isLoading: true });
    startTurnTimeout(set, turnId);

    try {
      if (sendWsConfirmation(set, true, turnId)) return;
      if (!sessionId) throw new Error("Thiếu phiên chat để xác nhận thao tác.");

      const response = await confirmRestAction(sessionId, true);
      if (!finishActiveTurn(set, turnId)) return;
      const assistantBubble: ChatBubble = {
        id: newId(),
        role: "assistant",
        content: response.reply,
      };
      set((state: AdminChatState) => ({
        messages: [...state.messages, assistantBubble],
      }));
    } catch (err) {
      if (!isActiveTurn(turnId)) return;
      failActiveTurn(
        set,
        toChatErrorMessage(err, "Lỗi khi xác nhận thao tác. Vui lòng thử lại."),
      );
    }
  },
}));

// ── Private helpers outside the store ────────────────────────────────────────

type SetFn = StoreApi<AdminChatStore>["setState"];
type GetFn = () => AdminChatStore;

function _showConfirmation(response: AdminChatResponse, set: SetFn): void {
  const assistantBubble: ChatBubble | null = response.reply
    ? { id: newId(), role: "assistant", content: response.reply }
    : null;

  set((state: AdminChatState) => ({
    messages: assistantBubble ? [...state.messages, assistantBubble] : state.messages,
    isLoading: false,
    pendingConfirmation: {
      payload: response.confirmation_payload!,
      reply: response.reply,
    },
  }));
}

function _connectWebSocket(
  sessionId: string,
  set: SetFn,
  get: GetFn,
): void {
  try {
    if (
      wsRef?.readyState === WS_CONNECTING ||
      wsRef?.readyState === WS_OPEN
    ) {
      return;
    }

    const currentSocket = wsRef;
    if (currentSocket) {
      connectionId += 1;
      wsRef = null;
      currentSocket.close();
    }

    const ws = createChatWebSocket(sessionId);
    const currentConnectionId = connectionId + 1;
    connectionId = currentConnectionId;
    wsRef = ws;
    const isCurrentSocket = () =>
      wsRef === ws && connectionId === currentConnectionId;

    ws.onopen = () => {
      if (!isCurrentSocket()) return;
      const token = getAccessToken();
      if (!token) {
        set({ error: "Thiếu token đăng nhập. Vui lòng đăng nhập lại." });
        ws.close();
        return;
      }
      ws.send(JSON.stringify({ type: "auth", token }));
    };

    ws.onmessage = (event: MessageEvent) => {
      if (!isCurrentSocket()) return;
      try {
        const msg = JSON.parse(event.data as string) as Record<string, unknown>;
        const type = msg.type as string;

        if (type === "stream") {
          const id = activeAssistantId;
          if (!id || !activeTurnId) return;
          set((state: AdminChatState) => ({
            messages: state.messages.map((m) =>
              m.id === id
                ? { ...m, content: m.content + String(msg.tokens ?? "") }
                : m,
            ),
          }));
        } else if (type === "stream_end" || type === "done") {
          const id = activeAssistantId;
          const turnId = activeTurnId;
          if (!turnId || !finishActiveTurn(set, turnId)) return;
          activeAssistantId = null;
          if (id) {
            const reply = typeof msg.reply === "string" ? msg.reply.trim() : "";
            set((state: AdminChatState) => ({
              messages: state.messages.map((m) =>
                m.id === id
                  ? { ...m, content: m.content || reply, streaming: false }
                  : m,
              ),
              unreadCount: state.isOpen ? 0 : state.unreadCount + 1,
            }));
          } else if (typeof msg.reply === "string" && msg.reply.trim()) {
            set((state: AdminChatState) => ({
              messages: [
                ...state.messages,
                { id: newId(), role: "assistant", content: msg.reply as string },
              ],
              unreadCount: state.isOpen ? 0 : state.unreadCount + 1,
            }));
          }
        } else if (type === "error") {
          const detail = String(
            msg.detail ?? "Trợ lý quản trị đang tạm thời không khả dụng. Vui lòng thử lại.",
          );
          maybeTriggerUnauthorizedFromWs(detail);
          failActiveTurn(set, detail);
        } else if (type === "requires_confirmation") {
          const payload = (msg.payload ?? {}) as Record<string, unknown>;
          const reply = String(msg.reply ?? "Vui lòng xác nhận thao tác.");
          const turnId = activeTurnId;
          const id = activeAssistantId;
          if (!turnId || !finishActiveTurn(set, turnId)) return;
          activeAssistantId = null;
          if (id) {
            set((state: AdminChatState) => ({
              messages: state.messages.map((m) =>
                m.id === id ? { ...m, content: reply, streaming: false } : m,
              ),
              pendingConfirmation: { payload, reply },
            }));
          } else {
            _showConfirmation(
              {
                session_id: get().sessionId ?? sessionId,
                reply,
                requires_confirmation: true,
                confirmation_payload: payload,
              },
              set,
            );
          }
        }
      } catch {
        set({ error: "Không thể xử lý phản hồi từ máy chủ." });
      }
    };

    ws.onerror = () => {
      if (!isCurrentSocket()) return;
      clearStreamingState(set);
      set({ error: "Mất kết nối WebSocket. Vui lòng thử lại." });
      wsRef = null;
    };

    ws.onclose = () => {
      if (!isCurrentSocket()) return;
      clearStreamingState(set);
      wsRef = null;
    };
  } catch {
    // WebSocket not available — REST fallback will be used
    wsRef = null;
  }
}
