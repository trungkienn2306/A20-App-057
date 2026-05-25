import Link from "next/link"
import type { ReactNode } from "react"

import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

type ButtonVariant = "default" | "secondary" | "outline" | "ghost" | "link" | "destructive"

interface StudentHeroAction {
  href: string
  label: string
  icon?: string
  variant?: ButtonVariant
}

interface StudentHeroStat {
  label: string
  value: string
  hint?: string
}

interface StudentHeroProps {
  eyebrow: string
  title: string
  description: string
  icon?: string
  actions?: StudentHeroAction[]
  stats?: StudentHeroStat[]
  aside?: ReactNode
  className?: string
}

interface StudentMetricItem {
  label: string
  value: string | number
  hint?: string
  icon: string
  tone?: "primary" | "success" | "warning" | "danger"
}

interface StudentMetricGridProps {
  items: StudentMetricItem[]
  className?: string
}

interface StudentProgressStepsProps {
  currentStep: number
  steps: string[]
  className?: string
}

interface StudentInfoPanelItem {
  icon?: string
  label: string
  value?: string
}

interface StudentInfoPanelProps {
  title: string
  icon: string
  items: StudentInfoPanelItem[]
  className?: string
}

const toneStyles = {
  primary: {
    iconWrap: "bg-primary/10 text-primary",
    accent: "bg-primary/10 text-primary/80",
  },
  success: {
    iconWrap: "bg-emerald-100 text-emerald-700",
    accent: "bg-emerald-100 text-emerald-700",
  },
  warning: {
    iconWrap: "bg-amber-100 text-amber-700",
    accent: "bg-amber-100 text-amber-700",
  },
  danger: {
    iconWrap: "bg-rose-100 text-rose-700",
    accent: "bg-rose-100 text-rose-700",
  },
} as const

export function StudentHero({
  eyebrow,
  title,
  description,
  icon = "school",
  actions = [],
  stats = [],
  aside,
  className,
}: StudentHeroProps) {
  return (
    <section
      className={cn(
        "relative overflow-hidden rounded-[2rem] border border-white/70 bg-white/88 px-6 py-6 shadow-[0_24px_80px_-44px_rgba(0,54,105,0.35)] backdrop-blur-xl sm:px-8 sm:py-7",
        "before:pointer-events-none before:absolute before:inset-0 before:bg-[radial-gradient(circle_at_top_left,_rgba(0,54,105,0.14),_transparent_34%),radial-gradient(circle_at_bottom_right,_rgba(19,77,139,0.08),_transparent_30%)]",
        className,
      )}
    >
      <div className="relative grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
        <div className="space-y-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-primary/10 bg-primary/5 px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.24em] text-primary/80">
            <span className="material-symbols-outlined text-[16px]">{icon}</span>
            {eyebrow}
          </div>

          <div className="space-y-3">
            <h1 className="max-w-3xl text-balance font-headline text-3xl font-black leading-tight tracking-[-0.03em] text-on-surface sm:text-4xl">
              {title}
            </h1>
            <p className="max-w-[65ch] text-sm leading-7 text-on-surface-variant sm:text-[15px]">
              {description}
            </p>
          </div>

          {actions.length > 0 && (
            <div className="flex flex-wrap items-center gap-3">
              {actions.map((action) => (
                <Button key={action.href} asChild variant={action.variant ?? "default"}>
                  <Link href={action.href}>
                    {action.icon && (
                      <span className="material-symbols-outlined text-[18px]">
                        {action.icon}
                      </span>
                    )}
                    {action.label}
                  </Link>
                </Button>
              ))}
            </div>
          )}

          {stats.length > 0 && (
            <div className="grid gap-3 sm:grid-cols-3">
              {stats.map((stat) => (
                <div
                  key={stat.label}
                  className="rounded-2xl border border-white/60 bg-white/75 px-4 py-4 shadow-[0_16px_32px_-28px_rgba(23,28,33,0.28)]"
                >
                  <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-on-surface-variant/70">
                    {stat.label}
                  </p>
                  <p className="mt-2 text-2xl font-semibold tracking-[-0.03em] text-on-surface tabular-nums">
                    {stat.value}
                  </p>
                  {stat.hint && (
                    <p className="mt-1 text-xs leading-5 text-on-surface-variant">
                      {stat.hint}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {aside && (
          <div className="relative rounded-[1.75rem] border border-white/70 bg-[linear-gradient(180deg,rgba(255,255,255,0.82),rgba(240,244,250,0.92))] p-5 shadow-[0_18px_40px_-32px_rgba(0,54,105,0.35)]">
            {aside}
          </div>
        )}
      </div>
    </section>
  )
}

export function StudentMetricGrid({ items, className }: StudentMetricGridProps) {
  return (
    <div className={cn("grid gap-3 sm:grid-cols-2 xl:grid-cols-4", className)}>
      {items.map((item) => {
        const tone = toneStyles[item.tone ?? "primary"]
        return (
          <article
            key={item.label}
            className="rounded-[1.5rem] border border-white/70 bg-white/82 p-4 shadow-[0_18px_42px_-34px_rgba(23,28,33,0.3)] backdrop-blur"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-on-surface-variant/70">
                  {item.label}
                </p>
                <p className="mt-2 text-3xl font-semibold tracking-[-0.04em] text-on-surface tabular-nums">
                  {item.value}
                </p>
                {item.hint && (
                  <p className="mt-1 text-xs leading-5 text-on-surface-variant">
                    {item.hint}
                  </p>
                )}
              </div>
              <div
                className={cn(
                  "flex h-11 w-11 items-center justify-center rounded-2xl",
                  tone.iconWrap,
                )}
              >
                <span className="material-symbols-outlined text-[20px]">{item.icon}</span>
              </div>
            </div>
            <div className="mt-4 h-1 rounded-full bg-surface-container-low">
              <div className={cn("h-full w-12 rounded-full", tone.accent)} />
            </div>
          </article>
        )
      })}
    </div>
  )
}

export function StudentProgressSteps({
  currentStep,
  steps,
  className,
}: StudentProgressStepsProps) {
  return (
    <div
      className={cn(
        "grid gap-3 rounded-[1.5rem] border border-white/65 bg-white/75 p-3 shadow-[0_18px_34px_-30px_rgba(0,54,105,0.24)] sm:grid-cols-3",
        className,
      )}
    >
      {steps.map((label, index) => {
        const stepNumber = index + 1
        const status =
          stepNumber < currentStep
            ? "complete"
            : stepNumber === currentStep
              ? "current"
              : "pending"

        return (
          <div
            key={label}
            className={cn(
              "flex min-h-20 items-start gap-3 rounded-[1.25rem] px-3 py-3 transition-colors",
              status === "current" && "bg-primary text-on-primary shadow-[0_16px_36px_-28px_rgba(0,54,105,0.6)]",
              status === "complete" && "bg-emerald-50 text-emerald-900",
              status === "pending" && "bg-surface-container-low text-on-surface-variant",
            )}
          >
            <div
              className={cn(
                "mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
                status === "current" && "bg-white/15 text-white",
                status === "complete" && "bg-emerald-100 text-emerald-700",
                status === "pending" && "bg-white text-on-surface-variant",
              )}
            >
              {status === "complete" ? (
                <span className="material-symbols-outlined text-[16px]">check</span>
              ) : (
                stepNumber
              )}
            </div>
            <div className="space-y-1">
              <p className="text-[11px] font-semibold uppercase tracking-[0.2em] opacity-75">
                bước {stepNumber}
              </p>
              <p className="text-sm font-semibold leading-6">{label}</p>
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function StudentInfoPanel({
  title,
  icon,
  items,
  className,
}: StudentInfoPanelProps) {
  return (
    <section
      className={cn(
        "overflow-hidden rounded-[1.5rem] border border-white/70 bg-white/84 shadow-[0_18px_42px_-34px_rgba(23,28,33,0.28)] backdrop-blur",
        className,
      )}
    >
      <div className="border-b border-outline-variant/20 bg-[linear-gradient(180deg,rgba(0,54,105,0.05),rgba(255,255,255,0))] px-5 py-4">
        <p className="flex items-center gap-2 text-sm font-semibold text-on-surface">
          <span className="material-symbols-outlined text-[18px] text-primary">
            {icon}
          </span>
          {title}
        </p>
      </div>
      <div className="divide-y divide-outline-variant/15">
        {items.map((item) => (
          <div key={`${item.label}-${item.value ?? ""}`} className="flex gap-3 px-5 py-4">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-2xl bg-primary/8 text-primary">
              <span className="material-symbols-outlined text-[16px]">
                {item.icon ?? "arrow_forward"}
              </span>
            </div>
            <div className="space-y-1">
              <p className="text-sm leading-6 text-on-surface-variant">
                {item.label}
                {item.value && (
                  <span className="ml-1 font-semibold text-on-surface">{item.value}</span>
                )}
              </p>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
