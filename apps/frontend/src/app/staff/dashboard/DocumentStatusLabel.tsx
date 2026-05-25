import type { DocumentStatus } from "@/types";

const STATUS_MAP: Record<DocumentStatus, { label: string; variant: "neutral" | "info" | "success" | "warning" | "danger" }> = {
  SUBMITTED: { label: "Đã nộp", variant: "neutral" },
  PENDING_AI: { label: "Chờ AI", variant: "info" },
  ROUTED_STEP_0: { label: "Bước 1", variant: "info" },
  ROUTED_STEP_1: { label: "Bước 2", variant: "info" },
  ROUTED_STEP_2: { label: "Bước 3", variant: "info" },
  ROUTED_STEP_3: { label: "Bước 4", variant: "info" },
  ROUTED_STEP_4: { label: "Bước 5", variant: "info" },
  ROUTED_STEP_5: { label: "Bước 6", variant: "info" },
  ROUTED_STEP_6: { label: "Bước 7", variant: "info" },
  ROUTED_STEP_7: { label: "Bước 8", variant: "info" },
  ROUTED_STEP_8: { label: "Bước 9", variant: "info" },
  ROUTED_STEP_9: { label: "Bước 10", variant: "info" },
  PROCESSING: { label: "Đang xử lý", variant: "warning" },
  NEEDS_UPDATE: { label: "Cần bổ sung", variant: "warning" },
  REJECTED: { label: "Từ chối", variant: "danger" },
  APPROVED_FINAL: { label: "Đã duyệt", variant: "success" },
  INVALID_IMAGE_REJECTED: { label: "Ảnh lỗi", variant: "danger" },
  PENDING_REVIEW_MANUAL: { label: "Chờ duyệt thủ công", variant: "warning" },
};

const VARIANT_STYLES = {
  neutral: { background: "var(--surface-container-high)", color: "var(--on-surface-variant)" },
  info: { background: "var(--primary-fixed)", color: "var(--primary)" },
  success: { background: "#dcfce7", color: "#15803d" },
  warning: { background: "var(--sla-near-bg)", color: "#92400e" },
  danger: { background: "var(--sla-overdue-bg)", color: "var(--tertiary)" },
};

export function DocumentStatusLabel({ status }: { status: DocumentStatus }) {
  const cfg = STATUS_MAP[status] ?? { label: status, variant: "neutral" as const };
  return (
    <span
      className="inline-flex items-center px-2 py-0.5 text-xs font-medium"
      style={{
        ...VARIANT_STYLES[cfg.variant],
        borderRadius: "var(--radius-full)",
      }}
    >
      {cfg.label}
    </span>
  );
}
