"use client"

import type { ReactNode } from "react"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { cn } from "@/lib/cn"
import type { Message } from "./useStudentChat"

interface ChatMessageProps {
  message: Message
  children?: ReactNode
}

const markdownAllowedElements = [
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
]

function renderMarkdown(content: string): ReactNode {
  return (
    <div className="prose prose-sm max-w-none break-words prose-p:leading-7 prose-p:my-2 prose-li:my-1 dark:prose-invert [&_table]:w-full [&_table]:border-collapse [&_td]:border [&_td]:border-outline-variant [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-outline-variant [&_th]:bg-surface-container-high [&_th]:px-2 [&_th]:py-1">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        allowedElements={markdownAllowedElements}
        unwrapDisallowed
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}

export function ChatMessage({ message, children }: ChatMessageProps) {
  const isUser = message.role === "user"
  const hasContent = message.content.length > 0

  return (
    <div className={cn("flex w-full items-end gap-2", isUser ? "justify-end" : "justify-start")}>
      {!isUser ? (
        <span className="mb-1 hidden h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary ring-1 ring-white/80 sm:inline-flex">
          <span className="material-symbols-outlined text-[18px]">auto_awesome</span>
        </span>
      ) : null}
      <div
        data-testid={isUser ? "student-chat-message-user" : "student-chat-message-assistant"}
        className={cn(
          "max-w-[88%] rounded-[1.35rem] px-4 py-3 text-sm transition-all duration-300",
          isUser
            ? "rounded-br-md bg-primary text-on-primary shadow-[0_18px_42px_-28px_rgba(0,54,105,0.82)]"
            : "rounded-bl-md bg-white/86 text-on-surface shadow-[0_18px_48px_-42px_rgba(0,54,105,0.5)] ring-1 ring-white/85 backdrop-blur",
        )}
      >
        {hasContent ? (
          isUser ? (
            <p className="whitespace-pre-wrap leading-7">
              {message.content}
            </p>
          ) : (
            renderMarkdown(message.content)
          )
        ) : message.isStreaming ? (
          <span className="inline-flex items-center gap-2 text-on-surface-variant/75">
            <span className="inline-flex items-center gap-1">
              <span className="h-2 w-2 animate-pulse rounded-full bg-current" />
              <span className="h-2 w-2 animate-pulse rounded-full bg-current [animation-delay:120ms]" />
              <span className="h-2 w-2 animate-pulse rounded-full bg-current [animation-delay:240ms]" />
            </span>
            {message.progress ?? "Đang xử lý yêu cầu..."}
          </span>
        ) : null}

        {message.isStreaming && hasContent ? (
          <div className="mt-2 inline-flex items-center gap-2 rounded-full bg-primary/6 px-3 py-1 text-xs font-medium text-primary/80">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-current" />
            {message.progress ?? "Đang sinh câu trả lời..."}
          </div>
        ) : null}

        {children}
      </div>
      {isUser ? (
        <span className="mb-1 hidden h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-on-surface text-white ring-1 ring-white/80 sm:inline-flex">
          <span className="material-symbols-outlined text-[18px]">person</span>
        </span>
      ) : null}
    </div>
  )
}
