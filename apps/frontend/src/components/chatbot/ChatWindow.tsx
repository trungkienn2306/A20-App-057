"use client";

import { useEffect, useRef, useState } from "react";
import { ChatMessage } from "./ChatMessage";
import { useChatWebSocket } from "./useChatWebSocket";
import { useChatStore } from "./chatStore";
import { cn } from "@/lib/cn";
import { getUserContext } from "@/lib/auth";

interface ChatWindowProps {
  open: boolean;
  onClose: () => void;
}

type Role = "STUDENT" | "STAFF" | "APPROVER" | "ADMIN";

function getPlaceholderByRole(role: Role | undefined, locale: "vi" | "en"): string {
  if (locale === "en") {
    switch (role) {
      case "STAFF":
      case "APPROVER":
        return "Ask about documents in your queue";
      case "ADMIN":
        return "Ask about system statistics";
      default:
        return "Ask about your own documents";
    }
  }
  switch (role) {
    case "STAFF":
    case "APPROVER":
      return "Hỏi về đơn đang xử lý";
    case "ADMIN":
      return "Hỏi về thống kê hệ thống";
    default:
      return "Hỏi về đơn từ của bạn";
  }
}

export function ChatWindow({ open, onClose }: ChatWindowProps) {
  const { messages, send, isStreaming, isConnected, error } = useChatWebSocket(open);
  const locale = useChatStore((s) => s.locale);
  const setLocale = useChatStore((s) => s.setLocale);
  const [input, setInput] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const role = (getUserContext()?.role as Role | undefined) ?? "STUDENT";

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isStreaming) return;
    send(input);
    setInput("");
  };

  const placeholder = getPlaceholderByRole(role, locale);
  const headerTitle = locale === "en" ? "Academic assistant" : "Trợ lý học vụ";
  const onlineText = locale === "en"
    ? (isConnected ? "Online" : "Connecting...")
    : (isConnected ? "Đang trực tuyến" : "Đang kết nối...");
  const emptyHint = locale === "en"
    ? "Ask anything about your document workflow."
    : "Hỏi bất kỳ điều gì về tiến trình đơn của bạn.";

  return (
    <div
      role="dialog"
      aria-label={headerTitle}
      className={cn(
        "fixed bottom-24 right-6 z-50 flex h-[32rem] w-[24rem] flex-col",
        "rounded-2xl bg-surface shadow-2xl border border-outline-variant",
        "overflow-hidden",
      )}
    >
      <header className="flex items-center justify-between border-b border-outline-variant bg-surface-container px-4 py-3">
        <div>
          <p className="text-sm font-semibold text-on-surface">{headerTitle}</p>
          <p className="text-xs text-on-surface-variant">{onlineText}</p>
        </div>
        <div className="flex items-center gap-1">
          <div
            role="group"
            aria-label="Language toggle"
            className="flex items-center rounded-full border border-outline-variant p-0.5 text-xs"
          >
            <button
              type="button"
              onClick={() => setLocale("vi")}
              className={cn(
                "rounded-full px-2 py-0.5",
                locale === "vi"
                  ? "bg-primary text-on-primary"
                  : "text-on-surface-variant hover:bg-on-surface/10",
              )}
              aria-pressed={locale === "vi"}
            >
              VI
            </button>
            <button
              type="button"
              onClick={() => setLocale("en")}
              className={cn(
                "rounded-full px-2 py-0.5",
                locale === "en"
                  ? "bg-primary text-on-primary"
                  : "text-on-surface-variant hover:bg-on-surface/10",
              )}
              aria-pressed={locale === "en"}
            >
              EN
            </button>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full p-1 text-on-surface-variant hover:bg-on-surface/10"
            aria-label={locale === "en" ? "Close" : "Đóng"}
          >
            <span className="material-symbols-outlined">close</span>
          </button>
        </div>
      </header>

      <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto bg-background p-4">
        {messages.length === 0 ? (
          <p className="text-center text-xs text-on-surface-variant">{emptyHint}</p>
        ) : (
          messages.map((m) => <ChatMessage key={m.id} message={m} />)
        )}
        {error ? (
          <p className="rounded-md bg-error-container px-3 py-2 text-xs text-on-error-container">
            {error}
          </p>
        ) : null}
      </div>

      <form
        onSubmit={handleSubmit}
        className="flex items-center gap-2 border-t border-outline-variant bg-surface-container px-3 py-2"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={isStreaming ? (locale === "en" ? "Answering..." : "Đang trả lời...") : placeholder}
          disabled={isStreaming || !isConnected}
          maxLength={4000}
          className={cn(
            "flex-1 rounded-full bg-surface px-4 py-2 text-sm",
            "border border-outline-variant focus:border-primary focus:outline-none",
            "disabled:opacity-60",
          )}
          aria-label={locale === "en" ? "Your question" : "Câu hỏi của bạn"}
        />
        <button
          type="submit"
          disabled={!input.trim() || isStreaming || !isConnected}
          className={cn(
            "rounded-full bg-primary px-4 py-2 text-sm font-medium text-on-primary",
            "hover:bg-primary/90 disabled:opacity-40",
          )}
        >
          {locale === "en" ? "Send" : "Gửi"}
        </button>
      </form>
    </div>
  );
}
