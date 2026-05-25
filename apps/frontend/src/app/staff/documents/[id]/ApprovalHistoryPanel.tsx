import { formatDistanceToNow } from "date-fns";
import { vi } from "date-fns/locale";
import type { ApprovalHistoryEntry } from "@/types";
import { cn } from "@/lib/cn";

const ACTION_LABELS: Record<string, string> = {
  VERIFIED: "Xác nhận",
  APPROVED: "Phê duyệt",
  REJECTED: "Từ chối",
  REQUEST_REVISION: "Yêu cầu bổ sung",
  TRANSFERRED: "Chuyển tiếp",
};

// Tailwind classes for each action — no inline style vars
const ACTION_DOT_CLASS: Record<string, string> = {
  VERIFIED: "bg-primary",
  APPROVED: "bg-green-600",
  REJECTED: "bg-red-600",
  REQUEST_REVISION: "bg-amber-600",
  TRANSFERRED: "bg-on-surface-variant",
};

const ACTION_TEXT_CLASS: Record<string, string> = {
  VERIFIED: "text-primary",
  APPROVED: "text-green-700",
  REJECTED: "text-red-700",
  REQUEST_REVISION: "text-amber-700",
  TRANSFERRED: "text-on-surface-variant",
};

interface Props {
  history: ApprovalHistoryEntry[];
}

export function ApprovalHistoryPanel({ history }: Props) {
  if (history.length === 0) return null;

  return (
    <div className="bg-surface-container-lowest rounded-xl p-4 shadow-ambient">
      <h3 className="text-sm font-semibold mb-3 font-headline text-on-surface">
        Lịch sử xử lý
      </h3>

      <ol className="relative space-y-4" aria-label="Lịch sử phê duyệt">
        {history.map((entry, idx) => (
          <li key={entry.id} className="flex gap-3">
            {/* Timeline dot */}
            <div className="flex flex-col items-center">
              <div
                className={cn(
                  "w-2.5 h-2.5 rounded-full flex-shrink-0 mt-1",
                  ACTION_DOT_CLASS[entry.action] ?? "bg-outline"
                )}
              />
              {idx < history.length - 1 && (
                <div className="w-px flex-1 mt-1 bg-surface-container" />
              )}
            </div>

            <div className="flex-1 pb-2">
              <div className="flex items-baseline justify-between gap-2">
                <span
                  className={cn(
                    "text-xs font-semibold",
                    ACTION_TEXT_CLASS[entry.action] ?? "text-on-surface"
                  )}
                >
                  {ACTION_LABELS[entry.action] ?? entry.action}
                </span>
                <time
                  className="text-xs flex-shrink-0 text-on-surface-variant"
                  dateTime={entry.created_at}
                >
                  {formatDistanceToNow(new Date(entry.created_at), {
                    addSuffix: true,
                    locale: vi,
                  })}
                </time>
              </div>
              <p className="text-xs mt-0.5 text-on-surface-variant">
                {entry.actor_name}
              </p>
              {entry.comment && (
                <p className="text-xs mt-1 italic text-on-surface">
                  &ldquo;{entry.comment}&rdquo;
                </p>
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
