"use client";

import { cn } from "@/lib/cn";
import type { ReactNode } from "react";
import type { ChatBubble } from "./useChatWebSocket";

interface ChatMessageProps {
  message: ChatBubble;
}

function renderInlineMarkdown(text: string): ReactNode[] {
  const tokens: ReactNode[] = [];
  const boldPattern = /\*\*(.+?)\*\*/g;
  let start = 0;
  let match = boldPattern.exec(text);
  let key = 0;

  while (match) {
    const [fullMatch, boldText] = match;
    if (match.index > start) {
      tokens.push(text.slice(start, match.index));
    }

    tokens.push(<strong key={`strong-${key}`}>{boldText}</strong>);
    key += 1;
    start = match.index + fullMatch.length;
    match = boldPattern.exec(text);
  }

  if (start < text.length) {
    tokens.push(text.slice(start));
  }

  return tokens;
}

function renderAssistantMarkdown(content: string): ReactNode {
  const lines = content.split(/\r?\n/);
  const blocks: ReactNode[] = [];
  let listItems: ReactNode[] = [];
  let key = 0;

  const flushList = () => {
    if (listItems.length === 0) return;
    blocks.push(
      <ul key={`ul-${key++}`} className="list-disc pl-5">
        {listItems}
      </ul>,
    );
    listItems = [];
  };

  for (const line of lines) {
    const bulletMatch = line.match(/^\s*[-*]\s+(.+)$/);
    if (bulletMatch) {
      listItems.push(<li key={`li-${key++}`}>{renderInlineMarkdown(bulletMatch[1])}</li>);
      continue;
    }

    flushList();
    if (!line.trim()) continue;

    blocks.push(
      <p key={`p-${key++}`} className="whitespace-pre-wrap">
        {renderInlineMarkdown(line)}
      </p>,
    );
  }

  flushList();
  return <div className="space-y-2 break-words">{blocks}</div>;
}

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === "user";
  const content = isUser ? (
    message.content || (message.streaming ? <span className="opacity-60">...</span> : null)
  ) : message.content ? (
    renderAssistantMarkdown(message.content)
  ) : message.streaming ? (
    <span className="opacity-60">...</span>
  ) : null;

  return (
    <div className={cn("flex w-full", isUser ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "max-w-[80%] rounded-2xl px-4 py-2 text-sm leading-relaxed shadow-sm",
          isUser
            ? "bg-primary text-on-primary"
            : "bg-surface-container text-on-surface border border-outline-variant",
        )}
      >
        {content}
        {message.streaming && message.content ? (
          <span className="ml-1 inline-block h-2 w-2 animate-pulse rounded-full bg-current" />
        ) : null}
      </div>
    </div>
  );
}
