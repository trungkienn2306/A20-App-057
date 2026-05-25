import { Button } from "@/components/ui/button"
import type { ChatError } from "./useStudentChat"

interface ChatStatusPanelProps {
  statusText: string
  error: ChatError | null
  canRetry: boolean
  canReconnect: boolean
  onRetry: () => void
  onReconnect: () => void
}

export function ChatStatusPanel({
  statusText,
  error,
  canRetry,
  canReconnect,
  onRetry,
  onReconnect,
}: ChatStatusPanelProps) {
  return (
    <aside className="rounded-[1.25rem] bg-white/58 px-3 py-2 shadow-[0_14px_42px_-38px_rgba(0,54,105,0.5)] ring-1 ring-white/80 backdrop-blur">
      <p className="text-xs font-medium text-on-surface-variant">{statusText}</p>
      {error ? (
        <div className="mt-2 space-y-3" role="alert">
          <p className="rounded-xl bg-error-container/70 px-3 py-2 text-xs leading-5 text-on-error-container">
            {error.message}
          </p>
          <div className="flex flex-wrap gap-2">
            {canReconnect ? (
              <Button type="button" size="sm" variant="outline" onClick={onReconnect}>
                Thử kết nối lại
              </Button>
            ) : null}
            {canRetry ? (
              <Button type="button" size="sm" variant="outline" onClick={onRetry}>
                Gửi lại câu gần nhất
              </Button>
            ) : null}
            {error.source === "auth" ? (
              <Button asChild type="button" size="sm" variant="outline">
                <a href="/login">Đăng nhập lại</a>
              </Button>
            ) : null}
          </div>
        </div>
      ) : null}
    </aside>
  )
}
