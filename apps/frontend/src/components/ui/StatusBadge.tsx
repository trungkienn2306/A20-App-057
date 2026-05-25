import { cn } from "@/lib/cn";

type BadgeVariant = "neutral" | "info" | "success" | "warning" | "danger";

const VARIANT_STYLES: Record<BadgeVariant, React.CSSProperties> = {
  neutral: {
    background: "var(--surface-container-high)",
    color: "var(--on-surface-variant)",
  },
  info: {
    background: "var(--primary-fixed)",
    color: "var(--primary)",
  },
  success: {
    background: "var(--status-success-bg)",
    color: "var(--status-success-fg)",
  },
  warning: {
    background: "var(--status-warning-bg)",
    color: "var(--status-warning-fg)",
  },
  danger: {
    background: "var(--sla-overdue-bg)",
    color: "var(--tertiary)",
  },
};

interface StatusBadgeProps {
  variant?: BadgeVariant;
  children: React.ReactNode;
  className?: string;
}

export function StatusBadge({ variant = "neutral", children, className }: StatusBadgeProps) {
  return (
    <span
      className={cn("inline-flex items-center px-2.5 py-0.5 text-xs font-medium", className)}
      style={{
        ...VARIANT_STYLES[variant],
        borderRadius: "var(--radius-full)",
      }}
    >
      {children}
    </span>
  );
}
