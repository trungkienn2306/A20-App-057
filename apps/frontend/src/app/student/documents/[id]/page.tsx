"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import Link from "next/link"
import { useParams, useRouter } from "next/navigation"
import { format } from "date-fns"
import { vi } from "date-fns/locale"
import { AlertTriangle } from "lucide-react"
import ReactMarkdown from "react-markdown"

import { RoutingHistoryList } from "@/components/student/RoutingHistoryList"
import { TimelineStepper } from "@/components/student/TimelineStepper"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { fetchDocumentDetail } from "@/services/documents"
import type { DocumentDetail, RoutingHistoryItem } from "@/services/documents"

const STATUS_LABELS: Record<string, string> = {
  PENDING_AI: "Đang xử lý AI",
  PENDING_REVIEW_MANUAL: "Chờ duyệt",
  PROCESSING: "Đang xử lý",
  APPROVED_FINAL: "Đã duyệt",
  REJECTED: "Từ chối",
  NEEDS_UPDATE: "Cần bổ sung",
  SUBMITTED: "Đã nộp",
}

const POLLING_INTERVAL = 15_000

function isRoutedStepStatus(status: string): boolean {
  return status.startsWith("ROUTED_STEP_")
}

function formatDate(iso: string): string {
  try {
    return format(new Date(iso), "dd/MM/yyyy HH:mm", { locale: vi })
  } catch {
    return iso
  }
}

function getRoutingTimestamp(item: RoutingHistoryItem): number {
  const time = new Date(item.created_at ?? item.timestamp).getTime()
  return Number.isFinite(time) ? time : 0
}

export default function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>()
  const router = useRouter()
  const [document, setDocument] = useState<DocumentDetail | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadDocument = useCallback(async () => {
    try {
      const data = await fetchDocumentDetail(id)
      setDocument(data)
      setError(null)
    } catch {
      setError("Không thể tải thông tin hồ sơ.")
    } finally {
      setIsLoading(false)
    }
  }, [id])

  useEffect(() => {
    loadDocument()
    const interval = setInterval(loadDocument, POLLING_INTERVAL)
    return () => clearInterval(interval)
  }, [loadDocument])

  const lastRejection = useMemo(() => {
    return (
      document?.routing_history
        ?.map((item, index) => ({ item, index, timestamp: getRoutingTimestamp(item) }))
        .filter(({ item }) => item.action === "REJECTED" || item.action === "REQUEST_REVISION")
        .sort((left, right) => {
          const timeDiff = right.timestamp - left.timestamp
          return timeDiff !== 0 ? timeDiff : right.index - left.index
        })[0]?.item ?? null
    )
  }, [document])

  if (isLoading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-10 w-32 rounded-full" />
        <div className="rounded-[1.75rem] border border-white/70 bg-white/84 p-6 shadow-[0_22px_60px_-42px_rgba(23,28,33,0.26)]">
          <Skeleton className="h-8 w-2/3" />
          <Skeleton className="mt-3 h-5 w-1/3" />
          <div className="mt-5 grid gap-3 sm:grid-cols-3">
            {[0, 1, 2].map((item) => (
              <Skeleton key={item} className="h-18 rounded-[1.25rem]" />
            ))}
          </div>
        </div>
      </div>
    )
  }

  if (error || !document) {
    return (
      <div className="rounded-[1.75rem] border border-rose-200 bg-white/88 px-6 py-16 text-center shadow-[0_22px_60px_-42px_rgba(23,28,33,0.26)]">
        <AlertTriangle className="mx-auto text-error" size={52} />
        <h1 className="mt-4 font-headline text-2xl font-bold tracking-[-0.03em] text-on-surface">
          Không thể mở hồ sơ
        </h1>
        <div className="mt-5 flex justify-center">
          <Button variant="outline" onClick={() => router.back()}>
            Quay lại
          </Button>
        </div>
      </div>
    )
  }

  const statusLabel = isRoutedStepStatus(document.status)
    ? (document.workflow_progress?.current_dept_name
        ? `${document.workflow_progress.current_dept_name} đang xử lý`
        : "Phòng ban đang xử lý")
    : STATUS_LABELS[document.status] ?? document.status
  const isTerminal =
    document.status === "APPROVED_FINAL" || document.status === "REJECTED"
  const isNeedsUpdate = document.status === "NEEDS_UPDATE"
  const docTypeId = (document as DocumentDetail & { doc_type_id?: string }).doc_type_id
  const confidencePct =
    document.ai_analysis?.confidence != null
      ? Math.round(document.ai_analysis.confidence * 100)
      : null

  const badgeVariant =
    document.status === "APPROVED_FINAL"
      ? "approved"
      : document.status === "REJECTED"
        ? "rejected"
        : document.status === "NEEDS_UPDATE"
          ? "warning"
          : "pending"

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <button
          onClick={() => router.back()}
          className="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-2 text-sm text-on-surface-variant shadow-[0_12px_28px_-24px_rgba(23,28,33,0.45)] transition-colors duration-200 hover:text-primary"
        >
          <span className="material-symbols-outlined text-[18px]">arrow_back</span>
          Danh sách hồ sơ
        </button>

        {!isTerminal && (
          <div className="inline-flex items-center gap-2 rounded-full bg-primary/8 px-3 py-2 text-xs font-medium text-primary">
            <span
              className="material-symbols-outlined animate-spin text-[15px]"
              style={{ animationDuration: "1.6s" }}
            >
              sync
            </span>
            Cập nhật mỗi 15 giây
          </div>
        )}
      </div>

      <section className="rounded-[1.75rem] border border-white/70 bg-white/84 p-5 shadow-[0_22px_60px_-42px_rgba(23,28,33,0.26)] backdrop-blur-xl sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full bg-primary/8 px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.22em] text-primary/75">
              <span className="material-symbols-outlined text-[16px]">description</span>
              chi tiết hồ sơ
            </div>
            <h1 className="font-headline text-3xl font-black tracking-[-0.04em] text-on-surface sm:text-4xl">
              {document.document_type_name}
            </h1>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={badgeVariant as never}>{statusLabel}</Badge>
              <span className="text-sm text-on-surface-variant">
                Nộp ngày {formatDate(document.created_at ?? "")}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {document.file_url && (
              <Button asChild variant="outline">
                <Link href={document.file_url}>
                  <span className="material-symbols-outlined text-[18px]">open_in_new</span>
                  Mở tệp
                </Link>
              </Button>
            )}
            {isNeedsUpdate && docTypeId && (
              <Button asChild>
                <Link href={`/student/e-forms/${docTypeId}?resubmit=${id}`}>
                  <span className="material-symbols-outlined text-[18px]">published_with_changes</span>
                  Bổ sung hồ sơ
                </Link>
              </Button>
            )}
          </div>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            { label: "Trạng thái", value: statusLabel },
            { label: "Tệp", value: document.file_name },
            {
              label: "Tiến độ",
              value: `${document.workflow_progress?.current_step ?? 0}/${document.workflow_progress?.total_steps ?? 0}`,
            },
            { label: "AI", value: confidencePct != null ? `${confidencePct}%` : "--" },
          ].map((item) => (
            <div
              key={item.label}
              className="rounded-[1.25rem] border border-outline-variant/15 bg-surface-container-low px-4 py-4"
            >
              <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-on-surface-variant/70">
                {item.label}
              </p>
              <p className="mt-2 text-sm font-semibold text-on-surface sm:text-base">
                {item.value}
              </p>
            </div>
          ))}
        </div>
      </section>

      {isNeedsUpdate && lastRejection && (
        <section className="rounded-[1.5rem] border border-amber-200 bg-amber-50/90 px-5 py-4">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 text-amber-600" size={18} />
            <div className="flex-1">
              <p className="text-sm font-semibold text-amber-900">
                Hồ sơ cần bổ sung
              </p>
              {lastRejection.comment && (
                <p className="mt-1 text-sm text-amber-800">
                  {lastRejection.comment}
                </p>
              )}
              <p className="mt-1 text-xs text-amber-700">
                {lastRejection.actor_name ?? "Phòng ban xử lý"} •{" "}
                {formatDate(lastRejection.created_at ?? lastRejection.timestamp)}
              </p>
            </div>
          </div>
        </section>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-5">
          <section className="rounded-[1.75rem] border border-white/70 bg-white/84 p-5 shadow-[0_22px_60px_-42px_rgba(23,28,33,0.26)] backdrop-blur-xl sm:p-6">
            <div className="mb-4 flex items-center justify-between gap-3">
              <h2 className="font-headline text-2xl font-bold tracking-[-0.03em] text-on-surface">
                Thông tin hồ sơ
              </h2>
              <Badge variant={badgeVariant as never}>{statusLabel}</Badge>
            </div>

            <div className="grid gap-3 md:grid-cols-2">
              {[
                { label: "Loại đơn", value: document.document_type_name },
                { label: "Tệp đính kèm", value: document.file_name },
                { label: "Ngày nộp", value: formatDate(document.created_at ?? "") },
                {
                  label: "Đơn vị hiện tại",
                  value: document.workflow_progress?.current_dept_name ?? "Đang cập nhật",
                },
              ].map((item) => (
                <div
                  key={item.label}
                  className="rounded-[1.25rem] border border-outline-variant/15 bg-surface-container-low px-4 py-4"
                >
                  <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-on-surface-variant/70">
                    {item.label}
                  </p>
                  <p className="mt-2 text-sm font-semibold leading-6 text-on-surface">
                    {item.value}
                  </p>
                </div>
              ))}
            </div>
          </section>

          {document.ai_analysis && (
            <section className="rounded-[1.75rem] border border-white/70 bg-white/84 p-5 shadow-[0_22px_60px_-42px_rgba(23,28,33,0.26)] backdrop-blur-xl sm:p-6">
              <div className="flex items-center justify-between gap-3">
                <h2 className="font-headline text-2xl font-bold tracking-[-0.03em] text-on-surface">
                  Phân tích AI
                </h2>
                <span className="rounded-full bg-primary/8 px-3 py-1.5 text-sm font-semibold text-primary">
                  {confidencePct != null ? `${confidencePct}%` : "--"}
                </span>
              </div>
              <div className="mt-4 h-2 rounded-full bg-primary/10">
                <div
                  className="h-full rounded-full bg-[linear-gradient(90deg,#003669,#2d5f9e)]"
                  style={{ width: `${confidencePct ?? 0}%` }}
                />
              </div>
              {typeof document.ai_analysis.extracted_data?.ai_result === "string" && (
                <div className="mt-6 rounded-2xl border border-primary/15 bg-primary/5 p-5 prose prose-sm max-w-none prose-p:text-sm prose-p:leading-6 prose-p:text-on-surface prose-strong:text-primary prose-ul:text-sm prose-ul:text-on-surface">
                  <ReactMarkdown>
                    {document.ai_analysis.extracted_data.ai_result}
                  </ReactMarkdown>
                </div>
              )}
            </section>
          )}

          <section className="rounded-[1.75rem] border border-white/70 bg-white/84 p-5 shadow-[0_22px_60px_-42px_rgba(23,28,33,0.26)] backdrop-blur-xl sm:p-6">
            <h2 className="font-headline text-2xl font-bold tracking-[-0.03em] text-on-surface">
              Lịch sử xử lý
            </h2>
            <div className="mt-4">
              <RoutingHistoryList history={document.routing_history} />
            </div>
          </section>
        </div>

        <aside className="space-y-4 xl:sticky xl:top-28 xl:self-start">
          <section className="rounded-[1.75rem] border border-white/70 bg-white/84 p-5 shadow-[0_22px_60px_-42px_rgba(23,28,33,0.26)] backdrop-blur-xl sm:p-6">
            <TimelineStepper progress={document.workflow_progress} />
          </section>

          <section className="rounded-[1.5rem] border border-white/70 bg-white/84 p-5 shadow-[0_18px_46px_-36px_rgba(23,28,33,0.26)] backdrop-blur-xl">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-primary/70">
              xử lý
            </p>
            <div className="mt-4 space-y-3">
              {[
                "Cập nhật tự động khi hồ sơ chưa kết thúc",
                "Mọi thay đổi sẽ quay về trang hồ sơ của tôi",
                "Liên hệ phòng phụ trách nếu cần hỗ trợ thêm",
              ].map((item) => (
                <div key={item} className="rounded-2xl bg-surface-container-low px-4 py-3 text-sm text-on-surface">
                  {item}
                </div>
              ))}
            </div>
          </section>
        </aside>
      </div>
    </div>
  )
}
