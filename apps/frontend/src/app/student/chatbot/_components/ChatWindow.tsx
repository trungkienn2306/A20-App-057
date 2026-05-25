"use client"

import Link from "next/link"
import { useEffect, useRef, useState, type FormEvent } from "react"
import { cn } from "@/lib/cn"
import type { DocumentTypeRead } from "@/types"
import { ChatMessage } from "./ChatMessage"
import { ChatStatusPanel } from "./ChatStatusPanel"
import { DocumentTypePickerCard } from "./DocumentTypePickerCard"
import { FormWidget } from "./FormWidget"
import { QuickActions } from "./QuickActions"
import { useStudentChat } from "./useStudentChat"

interface ChatWindowProps {
  sessionId: string
}

function formatSubmitStatus(status?: string): string {
  if (!status) return "Đã tiếp nhận"

  const routedStepMatch = status.match(/^ROUTED_STEP_(\d+)$/)
  if (routedStepMatch) {
    return `Đã tiếp nhận, đang xử lý bước ${Number(routedStepMatch[1]) + 1}`
  }

  const statusLabels: Record<string, string> = {
    SUBMITTED: "Đã nộp",
    PENDING_AI: "AI đang xử lý",
    PENDING_REVIEW_MANUAL: "Chờ cán bộ duyệt",
    PROCESSING: "Đang xử lý",
    APPROVED_FINAL: "Đã duyệt",
    REJECTED: "Từ chối",
    NEEDS_UPDATE: "Cần bổ sung",
  }

  return statusLabels[status] ?? "Đã tiếp nhận"
}

export function ChatWindow({ sessionId }: ChatWindowProps) {
  const {
    messages,
    state,
    isConnected,
    error,
    formAction,
    submitSuccess,
    sendMessage,
    openFormFromDocumentType,
    submitForm,
    cancelForm,
    retryLastMessage,
    reconnectNow,
  } = useStudentChat(sessionId)

  const [input, setInput] = useState("")
  const [showDocumentTypePicker, setShowDocumentTypePicker] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    })
  }, [messages, formAction, state, showDocumentTypePicker, submitSuccess])

  const isBusy = state === "SENDING" || state === "STREAMING" || state === "SUBMITTING"
  const inputDisabled = !isConnected || isBusy || state === "FORM_PENDING"
  const quickActionsDisabled = !isConnected || isBusy || state === "FORM_PENDING"

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (inputDisabled || !input.trim()) return
    sendMessage(input)
    setInput("")
  }

  const handleStartNewForm = () => {
    if (quickActionsDisabled) return
    setShowDocumentTypePicker(true)
  }

  const handleDocumentTypeSelect = (documentType: DocumentTypeRead) => {
    openFormFromDocumentType(documentType)
    setShowDocumentTypePicker(false)
  }

  const handleChangeFormType = () => {
    cancelForm()
    setShowDocumentTypePicker(true)
  }

  const statusLabel = !isConnected
    ? "Đang kết nối chatbot..."
    : state === "SENDING"
      ? "Đang gửi yêu cầu..."
      : state === "STREAMING"
        ? "Chatbot đang trả lời..."
        : state === "FORM_PENDING"
          ? "Vui lòng hoàn tất biểu mẫu."
          : state === "SUBMITTING"
            ? "Đang nộp hồ sơ..."
            : "Sẵn sàng"

  const placeholder = !isConnected
    ? "Đang kết nối tới trợ lý..."
    : inputDisabled
      ? "Vui lòng chờ trợ lý hoàn tất..."
      : "Nhập câu hỏi của bạn (Enter để gửi)"

  const showQuickActionsInEmptyState =
    messages.length === 0 && state === "IDLE" && !formAction && !showDocumentTypePicker

  const canRetry = Boolean(error?.retryable) && state === "IDLE" && !formAction
  const canReconnect = !isConnected || error?.source === "network"

  return (
    <section
      data-testid="student-chat-window"
      className="relative flex h-[calc(100dvh-13rem)] min-h-[34rem] flex-col overflow-hidden rounded-[2rem] bg-white/78 shadow-[0_30px_95px_-58px_rgba(0,54,105,0.48)] ring-1 ring-white/80 backdrop-blur-xl"
    >
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_10%_0%,rgba(0,54,105,0.12),transparent_28%),radial-gradient(circle_at_95%_18%,rgba(115,92,0,0.08),transparent_22%)]" />
      <header className="relative flex flex-wrap items-start justify-between gap-4 border-b border-white/70 bg-white/48 px-5 py-4 backdrop-blur-xl sm:px-6">
        <div className="space-y-1">
          <p className="text-[11px] font-semibold tracking-[0.24em] text-primary/70">
            trợ lý sinh viên
          </p>
          <h2 className="font-headline text-xl font-black tracking-[-0.035em] text-on-surface">
            Hỏi đáp & nộp đơn nhanh
          </h2>
        </div>
        <div
          data-testid="student-chat-status"
          className="inline-flex items-center gap-2 rounded-full bg-white/75 px-3 py-2 text-xs font-medium text-on-surface-variant shadow-[0_12px_36px_-30px_rgba(0,54,105,0.55)] ring-1 ring-white/80"
        >
          <span
            className={cn(
              "inline-block h-2.5 w-2.5 rounded-full shadow-[0_0_0_4px_rgba(255,255,255,0.9)]",
              isConnected ? "bg-emerald-500" : "bg-amber-500",
            )}
          />
          {statusLabel}
        </div>
      </header>

      <div
        ref={scrollRef}
        data-testid="student-chat-messages"
        className="relative flex-1 space-y-4 overflow-y-auto px-4 py-5 sm:px-6"
      >
        {showQuickActionsInEmptyState ? (
          <article className="grid gap-5 rounded-[1.5rem] bg-[linear-gradient(135deg,rgba(255,255,255,0.86),rgba(240,244,250,0.72))] p-5 shadow-[0_18px_56px_-46px_rgba(0,54,105,0.58)] ring-1 ring-white/80 md:grid-cols-[0.9fr_1.1fr] md:items-end">
            <div className="space-y-3">
              <span className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-primary text-on-primary shadow-[0_18px_34px_-22px_rgba(0,54,105,0.75)]">
                <span className="material-symbols-outlined text-[22px]">school</span>
              </span>
              <div className="space-y-2">
                <p className="text-lg font-semibold tracking-[-0.02em] text-on-surface">
                  Bạn muốn xử lý việc gì hôm nay?
                </p>
                <p className="max-w-[54ch] text-sm leading-6 text-on-surface-variant">
                  Chọn một gợi ý hoặc nhập câu hỏi riêng. Trợ lý sẽ giữ biểu mẫu và câu trả lời trong cùng một luồng.
                </p>
              </div>
            </div>
            <QuickActions
              disabled={quickActionsDisabled}
              onSendPrompt={sendMessage}
              onStartNewForm={handleStartNewForm}
            />
          </article>
        ) : null}

        {messages.map((m) => (
          <ChatMessage key={m.id} message={m} />
        ))}

        {showDocumentTypePicker ? (
          <ChatMessage
            message={{
              id: "document-type-picker",
              role: "assistant",
              content: "Bạn muốn nộp loại đơn nào?",
            }}
          >
            <DocumentTypePickerCard
              disabled={quickActionsDisabled}
              onSelect={handleDocumentTypeSelect}
              onCancel={() => setShowDocumentTypePicker(false)}
            />
          </ChatMessage>
        ) : null}

        {state === "FORM_PENDING" && formAction ? (
          <ChatMessage
            message={{
              id: `form-${formAction.doc_type_id}`,
              role: "assistant",
              content: `Bạn đã chọn “${formAction.doc_type_name}”. Vui lòng điền biểu mẫu bên dưới.`,
            }}
          >
            <FormWidget
              formAction={formAction}
              onSubmit={(data) => void submitForm(data)}
              onCancel={cancelForm}
              onChangeType={handleChangeFormType}
              isLoading={false}
            />
          </ChatMessage>
        ) : null}

        {state === "SUBMITTING" && formAction ? (
          <ChatMessage
            message={{
              id: `form-submitting-${formAction.doc_type_id}`,
              role: "assistant",
              content: "Đang gửi biểu mẫu...",
            }}
          >
            <FormWidget
              formAction={formAction}
              onSubmit={(data) => void submitForm(data)}
              onCancel={cancelForm}
              onChangeType={handleChangeFormType}
              isLoading
            />
          </ChatMessage>
        ) : null}

        {submitSuccess ? (
          <article className="rounded-[1.25rem] bg-emerald-50/90 p-4 text-sm shadow-[0_18px_48px_-40px_rgba(4,120,87,0.58)] ring-1 ring-emerald-200/80">
            <p className="font-semibold text-emerald-900">Nộp đơn thành công</p>
            <dl className="mt-2 grid gap-1 text-emerald-800 sm:grid-cols-2">
              <div>
                <dt className="text-xs text-emerald-700">Mã hồ sơ</dt>
                <dd className="font-medium">{submitSuccess.documentId ?? "N/A"}</dd>
              </div>
              <div>
                <dt className="text-xs text-emerald-700">Trạng thái</dt>
                <dd className="font-medium">{formatSubmitStatus(submitSuccess.status)}</dd>
              </div>
            </dl>
            <Link className="mt-3 inline-flex text-sm font-semibold text-emerald-900 underline-offset-4 hover:underline" href="/student/documents">
              Xem hồ sơ của tôi
            </Link>
          </article>
        ) : null}

        <ChatStatusPanel
          statusText={statusLabel}
          error={error}
          canRetry={canRetry}
          canReconnect={canReconnect}
          onRetry={retryLastMessage}
          onReconnect={reconnectNow}
        />

        {error ? (
          <QuickActions
            compact
            disabled={quickActionsDisabled}
            onSendPrompt={sendMessage}
            onStartNewForm={handleStartNewForm}
          />
        ) : null}
      </div>

      <form
        onSubmit={handleSubmit}
        className="relative flex items-center gap-2 border-t border-white/70 bg-white/60 px-4 py-3 backdrop-blur-xl sm:px-6"
      >
        <input
          type="text"
          data-testid="student-chat-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={placeholder}
          disabled={inputDisabled}
          maxLength={500}
          className={cn(
            "h-12 flex-1 rounded-2xl border border-white/80 bg-white/82 px-4 text-sm text-on-surface shadow-inner",
            "outline-none transition-all duration-300 placeholder:text-on-surface-variant/55",
            "focus:border-primary/35 focus:bg-white focus:shadow-[0_0_0_4px_rgba(0,54,105,0.08)]",
            "disabled:opacity-60",
          )}
          aria-label="Câu hỏi của bạn"
        />
        <button
          type="submit"
          data-testid="student-chat-send"
          disabled={inputDisabled || !input.trim()}
          className={cn(
            "inline-flex h-12 items-center gap-1 rounded-2xl bg-primary px-5 text-sm font-semibold text-on-primary",
            "shadow-[0_18px_36px_-24px_rgba(0,54,105,0.8)] transition-all duration-300 hover:-translate-y-0.5 hover:bg-primary/90 active:translate-y-0 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-40",
          )}
        >
          <span className="material-symbols-outlined text-[18px]">send</span>
          Gửi
        </button>
      </form>
    </section>
  )
}
