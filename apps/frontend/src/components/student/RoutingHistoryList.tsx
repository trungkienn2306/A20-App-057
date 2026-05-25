import { format } from "date-fns"

import { cn } from "@/lib/utils"
import type { RoutingHistoryItem } from "@/services/documents"

interface RoutingHistoryListProps {
  history: RoutingHistoryItem[]
}

const ACTION_DISPLAY: Record<
  string,
  { label: string; icon: string; tone: string; surface: string }
> = {
  SUBMITTED: {
    label: "Đã nộp hồ sơ",
    icon: "upload_file",
    tone: "text-primary",
    surface: "bg-primary/10",
  },
  APPROVED: {
    label: "Đã duyệt",
    icon: "task_alt",
    tone: "text-emerald-700",
    surface: "bg-emerald-100",
  },
  APPROVED_FINAL: {
    label: "Đã duyệt cuối",
    icon: "verified",
    tone: "text-emerald-700",
    surface: "bg-emerald-100",
  },
  REJECTED: {
    label: "Từ chối",
    icon: "cancel",
    tone: "text-rose-700",
    surface: "bg-rose-100",
  },
  REQUEST_REVISION: {
    label: "Yêu cầu bổ sung",
    icon: "rule",
    tone: "text-amber-700",
    surface: "bg-amber-100",
  },
  PROCESSING: {
    label: "Đang xử lý",
    icon: "pending_actions",
    tone: "text-sky-700",
    surface: "bg-sky-100",
  },
  PENDING_AI: {
    label: "Chờ xử lý AI",
    icon: "smart_toy",
    tone: "text-primary",
    surface: "bg-primary/10",
  },
}

export function RoutingHistoryList({ history }: RoutingHistoryListProps) {
  const formatTimestamp = (value: string) => {
    const dateTime = new Date(value)
    if (Number.isNaN(dateTime.getTime())) {
      return "N/A"
    }
    return format(dateTime, "dd/MM/yyyy HH:mm")
  }

  if (history.length === 0) {
    return (
      <div className="rounded-[1.5rem] border border-dashed border-outline-variant/35 bg-surface-container-low px-5 py-10 text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-3xl bg-primary/10 text-primary">
          <span className="material-symbols-outlined text-[22px]">history</span>
        </div>
        <p className="mt-4 text-sm leading-7 text-on-surface-variant">
          Chưa có lịch sử luân chuyển cho hồ sơ này.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {history.map((item, index) => {
        const display = ACTION_DISPLAY[item.action] ?? {
          label: item.action,
          icon: "hub",
          tone: "text-primary",
          surface: "bg-primary/10",
        }

        return (
          <article
            key={index}
            className="rounded-[1.5rem] border border-outline-variant/15 bg-surface-container-low px-4 py-4"
          >
            <div className="flex gap-4">
              <div
                className={cn(
                  "flex h-11 w-11 shrink-0 items-center justify-center rounded-[1rem]",
                  display.surface,
                )}
              >
                <span className={cn("material-symbols-outlined text-[18px]", display.tone)}>
                  {display.icon}
                </span>
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="text-sm font-semibold text-on-surface">
                      {item.dept_name}
                    </p>
                    <p className="mt-1 flex items-center gap-1.5 text-sm text-on-surface-variant">
                      <span className={cn("material-symbols-outlined text-[16px]", display.tone)}>
                        {display.icon}
                      </span>
                      {display.label}
                      {item.actor_name && (
                        <span className="text-on-surface-variant/70">
                          • {item.actor_name}
                        </span>
                      )}
                    </p>
                  </div>

                  <span className="text-xs text-on-surface-variant">
                    {formatTimestamp(item.timestamp ?? item.created_at)}
                  </span>
                </div>

                {item.comment && (
                  <div className="mt-3 rounded-[1rem] border border-amber-200/70 bg-white px-3 py-3 text-sm leading-7 text-on-surface-variant">
                    “{item.comment}”
                  </div>
                )}
              </div>
            </div>
          </article>
        )
      })}
    </div>
  )
}
