import { cn } from "@/lib/cn";
import { StatusBadge } from "./StatusBadge";
import type { ApprovalAction } from "@/types";

// ── Types ─────────────────────────────────────────────────────────────────────

interface AuditLogEntryProps {
  actorName: string;
  action: ApprovalAction;
  comment?: string | null;
  timestamp: string;
  isFirst?: boolean;
  className?: string;
}

// ── Action → badge variant mapping ────────────────────────────────────────────

type BadgeVariant = "neutral" | "info" | "success" | "warning" | "danger";

const ACTION_BADGE: Record<ApprovalAction, BadgeVariant> = {
  VERIFIED: "info",
  APPROVED: "success",
  REJECTED: "danger",
  REQUEST_REVISION: "warning",
  TRANSFERRED: "neutral",
};

const ACTION_LABEL: Record<ApprovalAction, string> = {
  VERIFIED: "Đã xác minh",
  APPROVED: "Đã duyệt",
  REJECTED: "Từ chối",
  REQUEST_REVISION: "Yêu cầu chỉnh sửa",
  TRANSFERRED: "Chuyển tiếp",
};

// ── AuditLogEntry ─────────────────────────────────────────────────────────────

export function AuditLogEntry({
  actorName,
  action,
  comment,
  timestamp,
  isFirst = false,
  className,
}: AuditLogEntryProps) {
  return (
    <div className={cn("relative flex gap-3", !isFirst && "pt-3", className)}>
      {/* Gold dot */}
      <div className="flex-shrink-0 flex flex-col items-center mt-1">
        <div
          className="w-2 h-2 rounded-full"
          style={{ background: "var(--secondary)" }}
          aria-hidden="true"
        />
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0 pb-3">
        {/* Top row: actor + action badge */}
        <div className="flex flex-wrap items-center gap-2">
          <span
            className="font-bold text-sm"
            style={{ color: "var(--on-surface)" }}
          >
            {actorName}
          </span>

          <StatusBadge variant={ACTION_BADGE[action]}>
            {ACTION_LABEL[action]}
          </StatusBadge>
        </div>

        {/* Comment */}
        {comment && (
          <p
            className="text-sm italic mt-1 leading-relaxed"
            style={{ color: "var(--on-surface-variant)" }}
          >
            &ldquo;{comment}&rdquo;
          </p>
        )}

        {/* Timestamp */}
        <time
          dateTime={timestamp}
          className="text-xs mt-1 block"
          style={{ color: "var(--on-surface-variant)", opacity: 0.7 }}
        >
          {timestamp}
        </time>
      </div>
    </div>
  );
}
