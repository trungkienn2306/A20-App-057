"use client"

import { useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { getAccessToken, getUserContext } from "@/lib/auth"
import { ChatWindow } from "./_components/ChatWindow"

const DEFAULT_HTTP_BASE = "http://localhost:8001/api/v1/student-chat"

function getHttpBase(): string {
  return process.env.NEXT_PUBLIC_STUDENT_CHAT_API_URL ?? DEFAULT_HTTP_BASE
}

interface CreateSessionResponse {
  session_id: string
  created_at: string
}

async function createStudentChatSession(token: string): Promise<CreateSessionResponse> {
  const response = await fetch(`${getHttpBase()}/sessions`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({}),
  })

  if (!response.ok) {
    throw new Error(`Không thể khởi tạo phiên trò chuyện (${response.status})`)
  }

  return (await response.json()) as CreateSessionResponse
}

export default function StudentChatbotPage() {
  const router = useRouter()
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isCreating, setIsCreating] = useState(true)

  useEffect(() => {
    const ctx = getUserContext()
    if (!ctx) {
      router.replace("/login")
      return
    }
    if (ctx.role !== "STUDENT") {
      router.replace("/")
      return
    }

    const token = getAccessToken()
    if (!token) {
      router.replace("/login")
      return
    }

    let cancelled = false
    setIsCreating(true)
    createStudentChatSession(token)
      .then((res) => {
        if (cancelled) return
        setSessionId(res.session_id)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        const message =
          err instanceof Error
            ? err.message
            : "Không thể khởi tạo phiên trò chuyện."
        setError(message)
      })
      .finally(() => {
        if (!cancelled) setIsCreating(false)
      })

    return () => {
      cancelled = true
    }
  }, [router])

  return (
    <main className="relative mx-auto max-w-6xl space-y-6 overflow-hidden px-1 pb-8">
      <div className="pointer-events-none absolute -right-24 top-10 h-56 w-56 rounded-full bg-primary/10 blur-3xl" />
      <header className="relative grid gap-5 lg:grid-cols-[1.05fr_0.95fr] lg:items-end">
        <div className="space-y-3">
          <p className="text-[11px] font-semibold tracking-[0.24em] text-primary/70">
            cổng sinh viên
          </p>
          <h1 className="max-w-3xl text-balance font-headline text-4xl font-black leading-[1.06] tracking-[-0.045em] text-on-surface sm:text-5xl">
            Trợ lý nộp đơn và tra cứu hồ sơ
          </h1>
        </div>
        <p className="max-w-[62ch] text-sm leading-7 text-on-surface-variant lg:pb-1">
          Nhắn để hỏi trạng thái hồ sơ, mở biểu mẫu nộp đơn mới, hoặc xem quy trình
          xử lý. Khi cần thông tin bổ sung, biểu mẫu xuất hiện ngay trong cuộc hội thoại.
        </p>
      </header>

      {isCreating ? (
        <section className="h-[32rem] overflow-hidden rounded-[2rem] bg-white/80 p-4 shadow-[0_28px_90px_-58px_rgba(0,54,105,0.46)] ring-1 ring-white/80 backdrop-blur-xl">
          <div className="grid h-full grid-rows-[auto_1fr_auto] gap-4 rounded-[1.5rem] bg-[radial-gradient(circle_at_20%_0%,rgba(0,54,105,0.08),transparent_32%),linear-gradient(180deg,rgba(246,249,255,0.88),rgba(255,255,255,0.72))] p-4">
            <div className="flex items-center justify-between">
              <div className="space-y-2">
                <div className="h-3 w-24 animate-pulse rounded-full bg-primary/15" />
                <div className="h-5 w-52 animate-pulse rounded-full bg-on-surface/10" />
              </div>
              <div className="h-8 w-28 animate-pulse rounded-full bg-primary/10" />
            </div>
            <div className="space-y-4 self-end">
              <div className="h-20 w-4/5 animate-pulse rounded-[1.25rem] bg-white/90 shadow-ambient" />
              <div className="ml-auto h-14 w-2/5 animate-pulse rounded-[1.25rem] bg-primary/20" />
              <div className="h-24 w-3/5 animate-pulse rounded-[1.25rem] bg-white/90 shadow-ambient" />
            </div>
            <p className="text-sm font-medium text-on-surface-variant">
              Đang khởi tạo phiên trò chuyện...
            </p>
          </div>
        </section>
      ) : error ? (
        <section
          role="alert"
          className="rounded-[1.5rem] bg-error-container/70 p-5 text-sm text-on-error-container shadow-[0_22px_70px_-50px_rgba(186,26,26,0.45)] ring-1 ring-red-200/70"
        >
          <p className="font-semibold">Không thể mở trợ lý sinh viên</p>
          <p className="mt-2 max-w-[62ch] leading-6">{error}</p>
        </section>
      ) : sessionId ? (
        <ChatWindow sessionId={sessionId} />
      ) : null}
    </main>
  )
}
