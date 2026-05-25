import { Button } from "@/components/ui/button"

interface QuickActionsProps {
  disabled?: boolean
  compact?: boolean
  onSendPrompt: (message: string) => void
  onStartNewForm: () => void
}

const ACTIONS = [
  {
    label: "Tra cứu hồ sơ",
    icon: "history_edu",
    onClick: (props: QuickActionsProps) => props.onSendPrompt("Liệt kê các hồ sơ gần đây của tôi"),
  },
  {
    label: "Nộp đơn mới",
    icon: "edit_document",
    onClick: (props: QuickActionsProps) => props.onStartNewForm(),
  },
  {
    label: "Các loại đơn",
    icon: "view_list",
    onClick: (props: QuickActionsProps) => props.onSendPrompt("Cho tôi xem các loại hồ sơ đang mở"),
  },
  {
    label: "Quy trình xử lý",
    icon: "account_tree",
    onClick: (props: QuickActionsProps) =>
      props.onSendPrompt("Tôi muốn xem quy trình xử lý của một loại hồ sơ"),
  },
]

export function QuickActions(props: QuickActionsProps) {
  return (
    <div className="space-y-3" data-testid="student-chat-quick-actions">
      <p className="text-xs font-semibold tracking-[0.04em] text-on-surface-variant">
        Gợi ý thao tác nhanh
      </p>
      <div className="grid gap-2 sm:grid-cols-2">
        {ACTIONS.map((action) => (
          <Button
            key={action.label}
            type="button"
            variant="outline"
            size={props.compact ? "sm" : "default"}
            disabled={props.disabled}
            onClick={() => action.onClick(props)}
            className="group justify-start rounded-2xl border-white/80 bg-white/70 px-3 shadow-[0_14px_36px_-32px_rgba(0,54,105,0.55)] backdrop-blur transition-all duration-300 hover:-translate-y-0.5 hover:bg-white hover:shadow-[0_18px_42px_-30px_rgba(0,54,105,0.68)] focus-visible:ring-primary/70 active:translate-y-0"
          >
            <span className="material-symbols-outlined text-[18px] text-primary transition-transform duration-300 group-hover:-rotate-3">
              {action.icon}
            </span>
            <span className="truncate">{action.label}</span>
          </Button>
        ))}
      </div>
    </div>
  )
}
