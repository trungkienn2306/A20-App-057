"use client";

/**
 * AdminChatWidget — floating chat button + sliding panel for Admin/Staff.
 *
 * Features:
 * - Bottom-right FAB with unread badge
 * - Sliding chat panel with message history
 * - User messages right-aligned, assistant messages left-aligned
 * - WebSocket streaming with REST fallback
 * - Confirmation dialog for destructive write operations
 * - Auto-scroll to latest message
 */

import { useEffect, useRef, useState, useCallback } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useAdminChatStore, type ChatBubble } from "@/store/adminChatStore";
import { getUserContext } from "@/lib/auth";
import type { UserRole } from "@/types";
import { ConfirmationDialog } from "./ConfirmationDialog";
import { cn } from "@/lib/cn";

const markdownAllowedElements = [
  "a",
  "blockquote",
  "br",
  "code",
  "em",
  "li",
  "ol",
  "p",
  "pre",
  "strong",
  "table",
  "tbody",
  "td",
  "th",
  "thead",
  "tr",
  "ul",
];

const SUGGESTED_PROMPTS_BY_ROLE: Record<Extract<UserRole, "ADMIN" | "STAFF" | "APPROVER">, string[]> = {
  ADMIN: [
    "Tôi muốn tạo phòng ban mới",
    "Có bao nhiêu tài khoản theo từng vai trò?",
    "Liệt kê các phòng ban đang có nhiều hồ sơ tồn",
    "Quy trình xử lý đơn xin học bổng"
  ],
  STAFF: [
    "Hồ sơ nào đang chờ tôi xử lý?",
    "Liệt kê hồ sơ cần bổ sung thông tin trong phòng ban của tôi",
    "Liệt kê các hồ sơ quá thời gian xử lý của phòng ban",
  ],
  APPROVER: [
    "Hồ sơ nào cần tôi phê duyệt?",
    "Tôi cần xử lý hồ sơ nào?",
    "Liệt kê các hồ sơ phê duyệt quá thời gian xử lý",
  ],
};

function getSuggestedPrompts(role: UserRole | undefined): string[] {
  if (role === "STAFF" || role === "APPROVER") {
    return SUGGESTED_PROMPTS_BY_ROLE[role];
  }
  return SUGGESTED_PROMPTS_BY_ROLE.ADMIN;
}

// ── Message bubble ────────────────────────────────────────────────────────────

interface MessageBubbleProps {
  bubble: ChatBubble;
}

function MessageBubble({ bubble }: MessageBubbleProps) {
  const isUser = bubble.role === "user";
  return (
    <div className={cn("flex", isUser ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "rounded-2xl px-4 py-2 text-sm leading-relaxed",
          isUser
            ? "max-w-[78%] rounded-br-sm bg-primary text-on-primary"
            : "max-w-[92%] rounded-bl-sm bg-surface-container text-on-surface",
          bubble.streaming && "animate-pulse",
          bubble.failed && "border border-error/30 bg-error-container text-on-error-container",
        )}
      >
        {isUser ? (
          <span className="break-words">
            {bubble.content || (bubble.streaming ? "…" : "")}
          </span>
        ) : (
          <div className="prose prose-sm max-w-none break-words dark:prose-invert prose-p:my-2 prose-ul:my-2 prose-ol:my-2 prose-pre:overflow-x-auto prose-code:break-all prose-table:my-0">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              skipHtml
              allowedElements={markdownAllowedElements}
              components={{
                a: ({ children, href }) => (
                  <a
                    href={href}
                    rel="noopener noreferrer nofollow"
                    target="_blank"
                  >
                    {children}
                  </a>
                ),
                table: ({ children }) => (
                  <div className="my-3 max-w-full overflow-x-auto rounded-lg border border-outline-variant bg-surface" data-testid="admin-chat-table-scroll">
                    <table className="min-w-[34rem] table-fixed border-collapse text-[11px] leading-snug">
                      {children}
                    </table>
                  </div>
                ),
                th: ({ children }) => (
                  <th className="max-w-40 whitespace-normal border border-outline-variant bg-surface-container-high px-2 py-1.5 text-left font-semibold text-on-surface">
                    <div className="line-clamp-3 break-words">{children}</div>
                  </th>
                ),
                td: ({ children }) => (
                  <td className="max-w-44 whitespace-normal break-words border border-outline-variant px-2 py-1.5 align-top text-on-surface [&_code]:break-all [&_p]:my-0">
                    <div className="line-clamp-4 break-words">{children}</div>
                  </td>
                ),
              }}
            >
              {bubble.content || (bubble.streaming ? "…" : "")}
            </ReactMarkdown>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Pending progress ─────────────────────────────────────────────────────────

const PROCESSING_STEPS = [
  "Đang tiếp nhận yêu cầu",
  "Đang phân tích câu hỏi",
  "Đang truy vấn dữ liệu",
  "Đang tổng hợp câu trả lời",
];

interface PendingProgressProps {
  activeStep: number;
}

function LoadingDots() {
  return (
    <span className="flex items-center gap-1.5" aria-hidden="true">
      {[0, 150, 300].map((delay) => (
        <span
          key={delay}
          className="h-1.5 w-1.5 animate-bounce rounded-full bg-primary"
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </span>
  );
}

function PendingProgress({ activeStep }: PendingProgressProps) {
  const safeStep = Math.min(activeStep, PROCESSING_STEPS.length - 1);

  return (
    <div className="flex justify-start">
      <div
        role="status"
        aria-live="polite"
        aria-label="Trợ lý đang xử lý"
        className="w-full max-w-[92%] rounded-2xl rounded-bl-sm bg-surface-container px-4 py-3 text-sm text-on-surface"
      >
        <div className="flex items-center gap-3 font-medium">
          <LoadingDots />
          <span>{PROCESSING_STEPS[safeStep]}...</span>
        </div>
      </div>
    </div>
  );
}

// ── Main widget ───────────────────────────────────────────────────────────────

export function AdminChatWidget() {
  const {
    isOpen,
    messages,
    isLoading,
    error,
    unreadCount,
    pendingConfirmation,
    openChat,
    closeChat,
    sendMessage,
    confirmAction,
    clearError,
  } = useAdminChatStore();

  const [inputText, setInputText] = useState("");
  const [activeProcessingStep, setActiveProcessingStep] = useState(0);
  const userRole = getUserContext()?.role;
  const suggestedPrompts = getSuggestedPrompts(userRole);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Auto-scroll to latest message
  useEffect(() => {
    const el = scrollRef.current;
    if (!el || typeof el.scrollTo !== "function") return;
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages, isLoading]);

  // Focus input when panel opens
  useEffect(() => {
    if (isOpen) {
      setTimeout(() => inputRef.current?.focus(), 100);
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isLoading) {
      setActiveProcessingStep(0);
      return;
    }

    const intervalId = window.setInterval(() => {
      setActiveProcessingStep((current) =>
        Math.min(current + 1, PROCESSING_STEPS.length - 1),
      );
    }, 1600);

    return () => window.clearInterval(intervalId);
  }, [isLoading]);

  const handleSubmit = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (!inputText.trim() || isLoading) return;
      void sendMessage(inputText);
      setInputText("");
    },
    [inputText, isLoading, sendMessage],
  );

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLInputElement>) => {
      if (e.key === "Escape") closeChat();
    },
    [closeChat],
  );

  return (
    <>
      {/* Confirmation dialog */}
      {pendingConfirmation && (
        <ConfirmationDialog
          payload={pendingConfirmation.payload}
          onConfirm={() => void confirmAction(true)}
          onCancel={() => void confirmAction(false)}
        />
      )}

      {/* Chat panel */}
      {isOpen && (
        <div
          role="dialog"
          aria-label="Trợ lý quản trị"
          aria-modal="true"
          className={cn(
            "fixed bottom-24 right-4 z-50 flex h-[min(42rem,calc(100vh-8rem))] w-[min(34rem,calc(100vw-2rem))] flex-col sm:right-6",
            "rounded-2xl bg-surface shadow-2xl border border-outline-variant",
            "overflow-hidden",
          )}
        >
          {/* Header */}
          <header className="flex items-center justify-between border-b border-outline-variant bg-[linear-gradient(135deg,rgba(0,54,105,0.08),rgba(255,255,255,0.92))] px-5 py-4">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-primary text-on-primary shadow-[0_16px_32px_-22px_rgba(0,54,105,0.75)]">
                <span className="material-symbols-outlined text-[21px]" aria-hidden="true">support_agent</span>
              </span>
              <div>
                <p className="text-sm font-semibold text-on-surface">
                  Trợ lý quản trị
                </p>
                <p className="text-xs text-on-surface-variant">
                  Dành cho Admin &amp; Staff
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={closeChat}
              aria-label="Đóng"
              className="rounded-full p-1 text-on-surface-variant hover:bg-on-surface/10 focus:outline-none focus:ring-2 focus:ring-primary"
            >
              <span className="material-symbols-outlined text-xl">close</span>
            </button>
          </header>

          {/* Message list */}
          <div
            ref={scrollRef}
            className="flex-1 space-y-4 overflow-y-auto bg-background p-5"
          >
            {messages.length === 0 && !isLoading && (
              <div className="rounded-2xl border border-dashed border-outline-variant bg-surface-container-low px-4 py-5">
                <p className="text-sm font-semibold text-on-surface">
                  Bạn cần hỗ trợ quản trị?
                </p>
                <p className="mt-1 text-xs leading-relaxed text-on-surface-variant">
                  Chọn gợi ý bên dưới hoặc nhập câu hỏi về phòng ban, người dùng, hồ sơ, thống kê và quy trình xử lý.
                </p>
                <div className="mt-4 grid gap-2">
                  {suggestedPrompts.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => void sendMessage(prompt)}
                      className="group flex items-center justify-between rounded-xl border border-outline-variant bg-surface px-3 py-2 text-left text-xs font-medium text-on-surface transition-all hover:border-primary/40 hover:bg-primary/5 focus:outline-none focus:ring-2 focus:ring-primary/30"
                    >
                      <span>{prompt}</span>
                      <span className="material-symbols-outlined text-[17px] text-primary transition-transform group-hover:translate-x-0.5" aria-hidden="true">
                        arrow_forward
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((bubble) =>
              bubble.streaming && !bubble.content ? (
                <PendingProgress key={bubble.id} activeStep={activeProcessingStep} />
              ) : (
                <MessageBubble key={bubble.id} bubble={bubble} />
              ),
            )}

            {isLoading && !messages.some((bubble) => bubble.streaming) && (
              <PendingProgress activeStep={activeProcessingStep} />
            )}

            {error && (
              <div role="alert" className="rounded-md bg-error-container px-3 py-2 text-xs text-on-error-container">
                {error}
                <button
                  type="button"
                  onClick={clearError}
                  className="ml-2 underline hover:no-underline"
                  aria-label="Đóng thông báo lỗi"
                >
                  Đóng
                </button>
              </div>
            )}
          </div>


          {/* Input form */}
          <form
            onSubmit={handleSubmit}
            className="flex items-center gap-3 border-t border-outline-variant bg-surface-container px-4 py-3"
          >
            <input
              ref={inputRef}
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={isLoading ? "Đang chờ trợ lý phản hồi..." : "Nhập câu hỏi..."}
              disabled={isLoading}
              maxLength={4000}
              aria-label="Câu hỏi của bạn"
              className={cn(
                "flex-1 rounded-full bg-surface px-4 py-2.5 text-sm",
                "border border-outline-variant focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20",
                "disabled:cursor-not-allowed disabled:bg-surface-container-high disabled:text-on-surface-variant",
              )}
            />
            <button
              type="submit"
              disabled={!inputText.trim() || isLoading}
              aria-label="Gửi"
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full bg-primary px-4 py-2.5 text-sm font-medium text-on-primary",
                "hover:bg-primary/90 disabled:cursor-not-allowed disabled:bg-surface-container-high disabled:text-on-surface-variant focus:outline-none focus:ring-2 focus:ring-primary",
              )}
            >
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">send</span>
              <span className="sr-only sm:not-sr-only">Gửi</span>
            </button>
          </form>
        </div>
      )}

      {/* Floating action button */}
      <button
        type="button"
        onClick={isOpen ? closeChat : openChat}
        aria-label={isOpen ? "Đóng chat" : "Mở chat"}
        aria-expanded={isOpen}
        className={cn(
          "fixed bottom-6 right-6 z-50 flex h-14 w-14 items-center justify-center",
          "rounded-full bg-secondary text-on-secondary shadow-lg",
          "hover:scale-105 transition-transform focus:outline-none focus:ring-2 focus:ring-secondary",
        )}
      >
        <span className="material-symbols-outlined text-2xl">
          {isOpen ? "close" : "support_agent"}
        </span>

        {!isOpen && unreadCount > 0 && (
          <span
            aria-label={`${unreadCount} tin nhắn chưa đọc`}
            className={cn(
              "absolute -right-1 -top-1 flex h-5 w-5 items-center justify-center",
              "rounded-full bg-error text-xs font-bold text-on-error",
            )}
          >
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>
    </>
  );
}
