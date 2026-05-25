// DEV1-MERGE: usable in student dashboard overview if needed

import { cn } from "@/lib/cn";

// ── Types ─────────────────────────────────────────────────────────────────────

type AccentVariant = "primary" | "secondary" | "surface";

interface BentoMetricCardProps {
  label: string;
  value: string | number;
  unit?: string;
  trend?: string;
  trendUp?: boolean;
  accent?: AccentVariant;
  wide?: boolean;
  className?: string;
}

// ── Accent config map ─────────────────────────────────────────────────────────

interface AccentConfig {
  background: string;
  color: string;
  valueColor: string;
}

const ACCENT_CONFIG: Record<AccentVariant, AccentConfig> = {
  primary: {
    background: "var(--primary-container)",
    color: "var(--on-primary)",
    valueColor: "var(--on-primary)",
  },
  secondary: {
    background: "var(--secondary-container)",
    color: "var(--on-surface)",
    valueColor: "var(--secondary)",
  },
  surface: {
    background: "var(--surface-container-lowest)",
    color: "var(--on-surface-variant)",
    valueColor: "var(--primary)",
  },
};

// ── Component ─────────────────────────────────────────────────────────────────

export function BentoMetricCard({
  label,
  value,
  unit,
  trend,
  trendUp,
  accent = "surface",
  wide = false,
  className,
}: BentoMetricCardProps) {
  const config = ACCENT_CONFIG[accent];

  const trendColor =
    trendUp === undefined
      ? "var(--on-surface-variant)"
      : trendUp
        ? "var(--status-success-fg)"
        : "var(--tertiary)";

  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-2xl p-6 flex flex-col justify-between gap-3",
        wide ? "md:col-span-2" : "",
        className
      )}
      style={{
        background: config.background,
        boxShadow: accent === "surface" ? "var(--shadow-float)" : undefined,
      }}
    >

      {/* Label */}
      <p
        className="text-sm font-semibold uppercase tracking-widest relative z-10"
        style={{ color: config.color, opacity: 0.75 }}
      >
        {label}
      </p>

      {/* Value row */}
      <div className="flex items-end gap-2 relative z-10">
        <span
          className="text-5xl font-black tracking-tighter leading-none"
          style={{
            fontFamily: "var(--font-serif)",
            color: config.valueColor,
          }}
        >
          {value}
        </span>
        {unit && (
          <span
            className="text-xl font-semibold mb-1"
            style={{ color: config.color, opacity: 0.65 }}
          >
            {unit}
          </span>
        )}
      </div>

      {/* Trend */}
      {trend && (
        <p
          className="text-xs font-medium relative z-10"
          style={{ color: trendColor }}
        >
          {trend}
        </p>
      )}
    </div>
  );
}
