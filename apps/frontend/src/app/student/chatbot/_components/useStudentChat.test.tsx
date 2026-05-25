import { act, renderHook, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { submitEForm } from "@/services/documents"
import type { DocumentTypeRead } from "@/types"
import { useStudentChat } from "./useStudentChat"

vi.mock("@/lib/auth", () => ({
  getAccessToken: () => "student.test.jwt",
}))

vi.mock("@/services/documents", () => ({
  submitEForm: vi.fn(),
}))

class MockWebSocket {
  static OPEN = 1
  static CLOSED = 3
  static instances: MockWebSocket[] = []

  readyState = MockWebSocket.OPEN
  onopen: ((event: unknown) => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: ((event: unknown) => void) | null = null
  onerror: ((event: unknown) => void) | null = null
  sent: string[] = []

  constructor(public url: string) {
    MockWebSocket.instances.push(this)
    queueMicrotask(() => this.onopen?.(null))
  }

  send(data: string) {
    this.sent.push(data)
  }

  close() {
    this.readyState = MockWebSocket.CLOSED
    this.onclose?.(null)
  }

  emit(payload: unknown) {
    this.onmessage?.({ data: JSON.stringify(payload) })
  }

  emitError() {
    this.onerror?.(null)
  }
}

describe("useStudentChat websocket recovery", () => {
  beforeEach(() => {
    MockWebSocket.instances = []
    vi.mocked(submitEForm).mockReset()
    ;(globalThis as unknown as { WebSocket: unknown }).WebSocket = MockWebSocket
  })

  it("returns to IDLE when socket closes during first response", async () => {
    const { result } = renderHook(() => useStudentChat("sess-student-1"))

    await waitFor(() => expect(MockWebSocket.instances.length).toBe(1))
    const ws = MockWebSocket.instances[0]

    act(() => {
      ws.emit({ type: "auth_ok", user_id: "student-1" })
    })

    await waitFor(() => expect(result.current.isConnected).toBe(true))

    act(() => {
      result.current.sendMessage("hi")
    })

    expect(result.current.state).toBe("SENDING")

    act(() => {
      ws.close()
    })

    await waitFor(() => expect(result.current.state).toBe("IDLE"))
    expect(result.current.messages.some((m) => m.isStreaming)).toBe(false)
  })

  it("updates the active assistant message with progress text", async () => {
    const { result } = renderHook(() => useStudentChat("sess-student-progress"))

    await waitFor(() => expect(MockWebSocket.instances.length).toBe(1))
    const ws = MockWebSocket.instances[0]

    act(() => {
      ws.emit({ type: "auth_ok", user_id: "student-progress" })
    })

    await waitFor(() => expect(result.current.isConnected).toBe(true))

    act(() => {
      result.current.sendMessage("Liệt kê hồ sơ")
      ws.emit({ type: "progress", message: "Đang tìm kiếm thông tin, đợi một chút..." })
    })

    const activeAssistant = result.current.messages.find((m) => m.role === "assistant")
    expect(activeAssistant?.progress).toBe("Đang tìm kiếm thông tin, đợi một chút...")
    expect(result.current.state).toBe("STREAMING")

    act(() => {
      ws.emit({ type: "done" })
    })

    await waitFor(() => {
      const assistant = result.current.messages.find((m) => m.role === "assistant")
      expect(assistant?.progress).toBeUndefined()
    })
  })

  it("does not reconnect when unmount cleanup closes socket", async () => {
    const { result, unmount } = renderHook(() => useStudentChat("sess-student-cleanup"))

    await waitFor(() => expect(MockWebSocket.instances.length).toBe(1))
    const ws = MockWebSocket.instances[0]

    act(() => {
      ws.emit({ type: "auth_ok", user_id: "student-cleanup" })
    })

    await waitFor(() => expect(result.current.isConnected).toBe(true))

    act(() => {
      result.current.sendMessage("hello")
    })

    expect(result.current.state).toBe("SENDING")

    vi.useFakeTimers()
    try {
      act(() => {
        unmount()
        vi.advanceTimersByTime(2100)
      })

      expect(MockWebSocket.instances).toHaveLength(1)
    } finally {
      vi.useRealTimers()
    }
  })

  it("opens a selected document type as a local UI form action", async () => {
    const { result } = renderHook(() => useStudentChat("sess-student-form"))

    await waitFor(() => expect(MockWebSocket.instances.length).toBe(1))
    const ws = MockWebSocket.instances[0]

    act(() => {
      ws.emit({ type: "auth_ok", user_id: "student-form" })
    })

    await waitFor(() => expect(result.current.isConnected).toBe(true))

    const documentType: DocumentTypeRead = {
      id: "00000000-0000-0000-0001-000000000003",
      name: "Khiếu nại điểm thi",
      sla_hours: 72,
      workflow_steps: [],
      required_fields: null,
      form_schema: {
        fields: [
          {
            id: "course_code",
            type: "SHORT_TEXT",
            label: "Mã học phần",
            required: true,
          },
        ],
      },
    }

    act(() => {
      result.current.openFormFromDocumentType(documentType)
    })

    expect(result.current.state).toBe("FORM_PENDING")
    expect(result.current.formAction).toMatchObject({
      doc_type_id: documentType.id,
      doc_type_name: documentType.name,
      sla_hours: documentType.sla_hours,
    })
    expect(result.current.messages).toEqual([])
    expect(ws.sent).toHaveLength(1)
    expect(JSON.parse(ws.sent[0])).toMatchObject({ type: "auth" })

    act(() => {
      result.current.cancelForm()
    })

    expect(result.current.state).toBe("IDLE")
    expect(result.current.formAction).toBeNull()
    expect(ws.sent).toHaveLength(1)
  })

  it("submits a local UI form without resuming the agent", async () => {
    vi.mocked(submitEForm).mockResolvedValue({
      document_id: "doc-001",
      status: "ROUTED_STEP_0",
    })

    const { result } = renderHook(() => useStudentChat("sess-student-local-submit"))

    await waitFor(() => expect(MockWebSocket.instances.length).toBe(1))
    const ws = MockWebSocket.instances[0]

    act(() => {
      ws.emit({ type: "auth_ok", user_id: "student-local-submit" })
      result.current.openFormFromDocumentType({
        id: "00000000-0000-0000-0001-000000000003",
        name: "Khiếu nại điểm thi",
        sla_hours: 72,
        workflow_steps: [],
        required_fields: null,
        form_schema: { fields: [] },
      })
    })

    await act(async () => {
      await result.current.submitForm({ reason: "Phúc khảo điểm" })
    })

    expect(submitEForm).toHaveBeenCalledWith({
      doc_type_id: "00000000-0000-0000-0001-000000000003",
      values: { reason: "Phúc khảo điểm" },
    })
    expect(result.current.state).toBe("IDLE")
    expect(result.current.formAction).toBeNull()
    expect(result.current.submitSuccess).toEqual({
      documentId: "doc-001",
      status: "ROUTED_STEP_0",
    })
    expect(result.current.messages).toEqual([])
    expect(ws.sent).toHaveLength(1)
    expect(JSON.parse(ws.sent[0])).toMatchObject({ type: "auth" })
  })

  it("returns to IDLE when socket errors during first response", async () => {
    const { result } = renderHook(() => useStudentChat("sess-student-2"))

    await waitFor(() => expect(MockWebSocket.instances.length).toBe(1))
    const ws = MockWebSocket.instances[0]

    act(() => {
      ws.emit({ type: "auth_ok", user_id: "student-2" })
      result.current.sendMessage("hello")
    })

    expect(result.current.state).toBe("SENDING")

    act(() => {
      ws.emitError()
    })

    await waitFor(() => expect(result.current.state).toBe("IDLE"))
    expect(result.current.error?.message).toMatch(/mất kết nối/i)
  })
})

