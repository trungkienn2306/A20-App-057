"use client"

import { useCallback, useEffect, useRef, useState } from "react"
import { getAccessToken } from "@/lib/auth"
import { submitEForm } from "@/services/documents"
import type { DocumentTypeRead } from "@/types"

export type ChatState =
  | "IDLE"
  | "SENDING"
  | "STREAMING"
  | "FORM_PENDING"
  | "SUBMITTING"

export type ChatErrorSource =
  | "network"
  | "auth"
  | "rate_limit"
  | "form"
  | "agent"
  | "unknown"

export interface ChatError {
  message: string
  code?: string
  source: ChatErrorSource
  retryable: boolean
}

export interface Message {
  id: string
  role: "user" | "assistant"
  content: string
  isStreaming?: boolean
  progress?: string
}

export interface FormAction {
  doc_type_id: string
  doc_type_name: string
  form_schema: Record<string, unknown>
  sla_hours?: number
}

export interface SubmitSuccess {
  documentId?: string
  status?: string
}

export interface UseStudentChatResult {
  messages: Message[]
  state: ChatState
  isConnected: boolean
  error: ChatError | null
  formAction: FormAction | null
  submitSuccess: SubmitSuccess | null
  sendMessage: (text: string) => void
  openFormFromDocumentType: (documentType: DocumentTypeRead) => void
  submitForm: (formData: Record<string, unknown>) => Promise<void>
  cancelForm: () => void
  retryLastMessage: () => void
  reconnectNow: () => void
}

const DEFAULT_WS_BASE = "ws://localhost:8001/api/v1/student-chat"
const RECONNECT_DELAY_MS = 2000
const WS_CONNECTING = 0
const WS_OPEN = 1

function getWsBase(): string {
  return process.env.NEXT_PUBLIC_STUDENT_CHAT_WS_URL ?? DEFAULT_WS_BASE
}

function newId(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID()
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`
}

function buildError(
  message: string,
  source: ChatErrorSource,
  retryable: boolean,
  code?: string,
): ChatError {
  return { message, source, retryable, code }
}

function parseSocketError(msg: Record<string, unknown>): ChatError {
  const code = String(msg.code ?? "")
  const detail = String(msg.detail ?? msg.tokens ?? "Đã xảy ra lỗi.")
  const retryable = Boolean(msg.retryable ?? true)

  if (code === "AUTH_INVALID") {
    return buildError("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "auth", false, code)
  }
  if (code === "RATE_LIMITED") {
    return buildError("Bạn gửi yêu cầu quá nhanh, vui lòng thử lại sau.", "rate_limit", false, code)
  }
  if (code === "PIPELINE_TIMEOUT") {
    return buildError("Chatbot phản hồi quá lâu, bạn có thể gửi lại yêu cầu.", "network", true, code)
  }
  if (code === "FORM_EXPIRED") {
    return buildError("Biểu mẫu đã hết hạn, vui lòng mở lại biểu mẫu.", "form", true, code)
  }
  return buildError(detail, "agent", retryable, code || undefined)
}

export function useStudentChat(sessionId: string | null): UseStudentChatResult {
  const [messages, setMessages] = useState<Message[]>([])
  const [state, setState] = useState<ChatState>("IDLE")
  const [isConnected, setIsConnected] = useState(false)
  const [error, setError] = useState<ChatError | null>(null)
  const [formAction, setFormAction] = useState<FormAction | null>(null)
  const [submitSuccess, setSubmitSuccess] = useState<SubmitSuccess | null>(null)

  const wsRef = useRef<WebSocket | null>(null)
  const connectionId = useRef(0)
  const activeAssistantId = useRef<string | null>(null)
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const shouldReconnect = useRef<boolean>(true)
  const pendingFormRef = useRef<FormAction | null>(null)
  const isAgentFormRef = useRef(false)
  const lastUserMessageRef = useRef<string | null>(null)

  const appendStreamTokens = useCallback((tokens: string) => {
    const id = activeAssistantId.current
    if (!id) return
    setMessages((prev) =>
      prev.map((m) => (m.id === id ? { ...m, content: m.content + tokens } : m)),
    )
    setState((prev) => (prev === "SENDING" || prev === "IDLE" ? "STREAMING" : prev))
  }, [])

  const updateAssistantProgress = useCallback((progress: string) => {
    const id = activeAssistantId.current
    if (!id) return
    setMessages((prev) =>
      prev.map((m) => (m.id === id ? { ...m, progress } : m)),
    )
    setState((prev) => (prev === "SENDING" || prev === "IDLE" ? "STREAMING" : prev))
  }, [])

  const finalizeStream = useCallback(() => {
    const id = activeAssistantId.current
    activeAssistantId.current = null
    if (id) {
      setMessages((prev) =>
        prev.map((m) => (m.id === id ? { ...m, isStreaming: false, progress: undefined } : m)),
      )
    }
    setState((prev) => (prev === "FORM_PENDING" ? prev : "IDLE"))
  }, [])

  const recoverFromSocketDrop = useCallback(() => {
    const id = activeAssistantId.current
    activeAssistantId.current = null
    if (id) {
      setMessages((prev) =>
        prev.map((m) => (m.id === id ? { ...m, isStreaming: false, progress: undefined } : m)),
      )
    }
    setState((prev) =>
      prev === "FORM_PENDING" || prev === "SUBMITTING" ? prev : "IDLE",
    )
  }, [])

  const openAssistantBubble = useCallback(() => {
    const bubble: Message = {
      id: newId(),
      role: "assistant",
      content: "",
      isStreaming: true,
    }
    activeAssistantId.current = bubble.id
    setMessages((prev) => [...prev, bubble])
  }, [])

  const connect = useCallback(() => {
    if (!sessionId) return

    const currentSocket = wsRef.current
    if (
      currentSocket?.readyState === WS_CONNECTING ||
      currentSocket?.readyState === WS_OPEN
    ) {
      return
    }

    const token = getAccessToken()
    if (!token) {
      setError(buildError("Bạn cần đăng nhập để sử dụng trợ lý.", "auth", false, "AUTH_INVALID"))
      return
    }

    if (reconnectTimer.current) clearTimeout(reconnectTimer.current)
    reconnectTimer.current = null

    if (currentSocket) {
      connectionId.current += 1
      wsRef.current = null
      currentSocket.close()
    }

    const url = `${getWsBase().replace(/\/$/, "")}/ws/${encodeURIComponent(sessionId)}`
    let ws: WebSocket
    try {
      ws = new WebSocket(url)
    } catch (err) {
      setError(
        buildError(
          err instanceof Error ? err.message : "Không thể mở kết nối.",
          "network",
          true,
        ),
      )
      return
    }

    const currentConnectionId = connectionId.current + 1
    connectionId.current = currentConnectionId
    wsRef.current = ws
    const isCurrentSocket = () =>
      wsRef.current === ws && connectionId.current === currentConnectionId

    ws.onopen = () => {
      if (!isCurrentSocket()) return
      ws.send(JSON.stringify({ type: "auth", token }))
    }

    ws.onmessage = (event) => {
      if (!isCurrentSocket()) return
      let msg: Record<string, unknown>
      try {
        msg = JSON.parse(event.data) as Record<string, unknown>
      } catch {
        return
      }

      const type = String(msg.type ?? "")

      if (type === "auth_ok") {
        setIsConnected(true)
        setError(null)
        if (pendingFormRef.current) {
          setFormAction(pendingFormRef.current)
          setState("FORM_PENDING")
        }
        return
      }

      if (type === "progress") {
        if (!activeAssistantId.current) openAssistantBubble()
        updateAssistantProgress(String(msg.message ?? "Đang xử lý yêu cầu..."))
        return
      }

      if (type === "stream") {
        if (!activeAssistantId.current) openAssistantBubble()
        appendStreamTokens(String(msg.tokens ?? ""))
        return
      }

      if (type === "done" || type === "stream_end") {
        finalizeStream()
        return
      }

      if (type === "form_action") {
        const action: FormAction = {
          doc_type_id: String(msg.doc_type_id ?? ""),
          doc_type_name: String(msg.doc_type_name ?? ""),
          form_schema: (msg.form_schema as Record<string, unknown>) ?? {},
          sla_hours:
            typeof msg.sla_hours === "number"
              ? msg.sla_hours
              : undefined,
        }
        pendingFormRef.current = action
        isAgentFormRef.current = true
        setFormAction(action)
        setState("FORM_PENDING")
        finalizeStream()
        return
      }

      if (type === "error") {
        setError(parseSocketError(msg))
        recoverFromSocketDrop()
      }
    }

    ws.onclose = () => {
      if (!isCurrentSocket()) return
      const shouldRetry = shouldReconnect.current
      wsRef.current = null
      setIsConnected(false)
      if (!shouldRetry) return
      setError(buildError("Mất kết nối, đang thử kết nối lại...", "network", true))
      recoverFromSocketDrop()
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current)
      reconnectTimer.current = setTimeout(connect, RECONNECT_DELAY_MS)
    }

    ws.onerror = () => {
      if (!isCurrentSocket()) return
      setError(buildError("Mất kết nối tới trợ lý. Đang thử lại...", "network", true))
      recoverFromSocketDrop()
    }
  }, [
    sessionId,
    appendStreamTokens,
    finalizeStream,
    openAssistantBubble,
    recoverFromSocketDrop,
    updateAssistantProgress,
  ])

  useEffect(() => {
    shouldReconnect.current = true
    connect()
    return () => {
      shouldReconnect.current = false
      connectionId.current += 1
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current)
      reconnectTimer.current = null
      wsRef.current?.close()
      wsRef.current = null
    }
  }, [connect])

  const sendMessage = useCallback(
    (text: string) => {
      const trimmed = text.trim()
      if (!trimmed) return
      const ws = wsRef.current
      if (!ws || ws.readyState !== WS_OPEN) {
        setError(buildError("Chưa sẵn sàng — đang kết nối lại...", "network", true))
        return
      }

      lastUserMessageRef.current = trimmed
      setSubmitSuccess(null)

      const userBubble: Message = {
        id: newId(),
        role: "user",
        content: trimmed,
      }
      setMessages((prev) => [...prev, userBubble])
      setState("SENDING")
      setError(null)
      openAssistantBubble()

      ws.send(JSON.stringify({ type: "message", message: trimmed }))
    },
    [openAssistantBubble],
  )

  const openFormFromDocumentType = useCallback((documentType: DocumentTypeRead) => {
    const action: FormAction = {
      doc_type_id: documentType.id,
      doc_type_name: documentType.name,
      form_schema: documentType.form_schema ? { ...documentType.form_schema } : {},
      sla_hours: documentType.sla_hours,
    }

    pendingFormRef.current = action
    isAgentFormRef.current = false
    setSubmitSuccess(null)
    setError(null)
    setFormAction(action)
    setState("FORM_PENDING")
  }, [])

  const submitForm = useCallback(
    async (formData: Record<string, unknown>) => {
      if (!formAction) return
      setState("SUBMITTING")
      setError(null)
      try {
        const result = await submitEForm({
          doc_type_id: formAction.doc_type_id,
          values: formData,
        })

        const ws = wsRef.current
        const isSocketOpen = ws?.readyState === WebSocket.OPEN
        const shouldResumeAgent = isSocketOpen && isAgentFormRef.current
        if (shouldResumeAgent) {
          ws.send(
            JSON.stringify({
              type: "form_result",
              success: true,
              document_id: result.document_id,
            }),
          )
        }

        setSubmitSuccess({
          documentId: result.document_id,
          status: result.status,
        })
        pendingFormRef.current = null
        isAgentFormRef.current = false
        setFormAction(null)

        if (shouldResumeAgent) {
          setState("STREAMING")
          openAssistantBubble()
        } else {
          setState("IDLE")
          if (!isSocketOpen) {
            setError(buildError("Nộp đơn thành công nhưng kết nối chat bị gián đoạn.", "network", true))
          }
        }
      } catch (err) {
        const message =
          err instanceof Error ? err.message : "Không thể nộp đơn. Vui lòng thử lại."
        setError(buildError(message, "form", true, "FORM_SUBMIT_FAILED"))
        setState("FORM_PENDING")
      }
    },
    [formAction, openAssistantBubble],
  )

  const cancelForm = useCallback(() => {
    const ws = wsRef.current
    if (isAgentFormRef.current && ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "form_result", success: false }))
    }
    pendingFormRef.current = null
    isAgentFormRef.current = false
    setFormAction(null)
    setState("IDLE")
  }, [])

  const retryLastMessage = useCallback(() => {
    const last = lastUserMessageRef.current
    if (!last) return
    if (state !== "IDLE" || formAction) return
    sendMessage(last)
  }, [state, formAction, sendMessage])

  const reconnectNow = useCallback(() => {
    connect()
  }, [connect])

  return {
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
  }
}
