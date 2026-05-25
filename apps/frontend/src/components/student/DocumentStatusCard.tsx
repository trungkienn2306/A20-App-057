"use client"

import Link from "next/link"
import { format } from "date-fns"

import { badgeVariants } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import type { DocumentListItem, DocumentStatus } from "@/services/documents"

const STATUS_LABELS: Partial<Record<DocumentStatus, string>> = {
  SUBMITTED: "Đã nộp",
  PENDING_AI: "AI đang xử lý",
  PENDING_REVIEW_MANUAL: "Chờ duyệt",
  PROCESSING: "Đang xử lý",
  APPROVED_FINAL: "Đã duyệt",
  REJECTED: "Từ chối",
  NEEDS_UPDATE: "Cần bổ sung",
}

const STATUS_VARIANTS: Partial<Record<DocumentStatus, string>> = {
  SUBMITTED: "pending",
  PENDING_AI: "pending_ai",
  PENDING_REVIEW_MANUAL: "pending",
  PROCESSING: "processing",
  APPROVED_FINAL: "approved",
  REJECTED: "rejected",
  NEEDS_UPDATE: "warning",
}

const STATUS_ICONS: Partial<Record<DocumentStatus, string>> = {
  SUBMITTED: "outgoing_mail",
  PENDING_AI: "smart_toy",
  PENDING_REVIEW_MANUAL: "rate_review",
  PROCESSING: "pending_actions",
  APPROVED_FINAL: "task_alt",
  REJECTED: "cancel",
  NEEDS_UPDATE: "rule",
}

const ICON_STYLES: Partial<Record<DocumentStatus, { wrap: string; text: string; line: string }>> = {
  SUBMITTED: {
    wrap: "bg-slate-100",
    text: "text-slate-700",
    line: "bg-slate-300",
  },
  PENDING_AI: {
    wrap: "bg-primary/10",
    text: "text-primary",
    line: "bg-primary/20",
  },
  PENDING_REVIEW_MANUAL: {
    wrap: "bg-sky-100",
    text: "text-sky-700",
    line: "bg-sky-200",
  },
  PROCESSING: {
    wrap: "bg-amber-100",
    text: "text-amber-700",
    line: "bg-amber-200",
  },
  APPROVED_FINAL: {
    wrap: "bg-emerald-100",
    text: "text-emerald-700",
    line: "bg-emerald-200",
  },
  REJECTED: {
    wrap: "bg-rose-100",
    text: "text-rose-700",
    line: "bg-rose-200",
  },
  NEEDS_UPDATE: {
    wrap: "bg-orange-100",
    text: "text-orange-700",
    line: "bg-orange-200",
  },
}

const ACTIVE_STATUSES: DocumentStatus[] = [
  "SUBMITTED",
  "PENDING_AI",
  "PENDING_REVIEW_MANUAL",
  "PROCESSING",
]

function isRoutedStepStatus(status: string): boolean {
  return status.startsWith("ROUTED_STEP_")
}

interface DocumentStatusCardProps {
  document: DocumentListItem
}

export function DocumentStatusCard({ document }: DocumentStatusCardProps) {
  const formattedDate = format(new Date(document.created_at), "dd/MM/yyyy")
  const hasFileName = document.file_name.trim().length > 0
  const isRoutedStep = isRoutedStepStatus(document.status)
  const statusLabel = isRoutedStep
    ? (document.current_dept_name?.trim()
        ? `${document.current_dept_name.trim()} đang xử lý`
        : "Phòng ban đang xử lý")
    : STATUS_LABELS[document.status] ?? document.status
  const badgeVariant = isRoutedStep
    ? "processing"
    : STATUS_VARIANTS[document.status] ?? "default"
  const icon = isRoutedStep ? "apartment" : STATUS_ICONS[document.status] ?? "description"
  const iconStyle =
    (isRoutedStep
      ? ICON_STYLES.PROCESSING
      : ICON_STYLES[document.status] ?? ICON_STYLES.PENDING_AI) ??
    ICON_STYLES.SUBMITTED!
  const isActive = isRoutedStep || ACTIVE_STATUSES.includes(document.status)

  return (
    <Link href={`/student/documents/${document.id}`} className="group block">
      <article
        className={cn(
          "relative overflow-hidden rounded-[1.5rem] border border-white/70 bg-white/82 p-5 shadow-[0_18px_42px_-34px_rgba(23,28,33,0.3)] transition-all duration-200",
          "hover:-translate-y-0.5 hover:border-primary/25 hover:shadow-[0_24px_54px_-34px_rgba(0,54,105,0.35)]",
        )}
      >
        <div className="absolute inset-y-5 left-0 w-1 rounded-r-full bg-transparent transition-colors duration-200 group-hover:bg-primary/50" />

        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex min-w-0 items-start gap-4">
            <div
              className={cn(
                "flex h-[52px] w-[52px] shrink-0 items-center justify-center rounded-[1.25rem]",
                iconStyle.wrap,
              )}
            >
              <span className={cn("material-symbols-outlined text-[22px]", iconStyle.text)}>
                {icon}
              </span>
            </div>

            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="truncate font-headline text-lg font-bold tracking-[-0.03em] text-on-surface transition-colors duration-200 group-hover:text-primary">
                  {document.document_type_name}
                </h3>
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-colors",
                    badgeVariants({ variant: badgeVariant as never }),
                  )}
                >
                  {isActive && <span className={cn("h-1.5 w-1.5 rounded-full animate-pulse", iconStyle.line)} />}
                  {statusLabel}
                </span>
              </div>

              <div
                className={cn(
                  "mt-3 gap-2 text-sm text-on-surface-variant",
                  hasFileName ? "grid sm:grid-cols-2" : "inline-grid",
                )}
              >
                {hasFileName && (
                  <div className="flex items-center gap-2 rounded-2xl bg-surface-container-low px-3 py-2">
                    <span className="material-symbols-outlined text-[16px] text-on-surface-variant/70">
                      attach_file
                    </span>
                    <span className="truncate">{document.file_name}</span>
                  </div>
                )}
                <div className="flex items-center gap-2 rounded-2xl bg-surface-container-low px-3 py-2">
                  <span className="material-symbols-outlined text-[16px] text-on-surface-variant/70">
                    calendar_today
                  </span>
                  <span>Nộp ngày {formattedDate}</span>
                </div>
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between gap-3 lg:justify-end">
            <div className="text-right">
              <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-on-surface-variant/65">
                chi tiết
              </p>
              <p className="text-sm text-on-surface-variant">
                Xem lịch sử xử lý và hành động tiếp theo
              </p>
            </div>
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-surface-container-low text-on-surface-variant transition-all duration-200 group-hover:bg-primary group-hover:text-on-primary">
              <span className="material-symbols-outlined text-[18px] transition-transform duration-200 group-hover:translate-x-0.5">
                arrow_forward
              </span>
            </div>
          </div>
        </div>
      </article>
    </Link>
  )
}
