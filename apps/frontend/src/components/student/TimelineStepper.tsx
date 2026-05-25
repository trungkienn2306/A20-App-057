import { cn } from "@/lib/utils"
import type { WorkflowProgress } from "@/services/documents"

interface TimelineStepperProps {
  progress: WorkflowProgress
}

export function TimelineStepper({ progress }: TimelineStepperProps) {
  const steps = Array.from({ length: progress.total_steps }, (_, index) => {
    const stepNumber = index + 1
    let status: "completed" | "in_progress" | "pending" = "pending"

    if (stepNumber < progress.current_step) {
      status = "completed"
    } else if (stepNumber === progress.current_step) {
      status = "in_progress"
    }

    return { number: stepNumber, status }
  })

  return (
    <div>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-headline text-2xl font-bold tracking-[-0.03em] text-on-surface">
            Tiến trình
          </h3>
        </div>
        <span className="rounded-full bg-primary/8 px-3 py-1.5 text-xs font-semibold text-primary">
          {progress.current_step}/{progress.total_steps}
        </span>
      </div>

      <div className="mt-4 rounded-[1.25rem] border border-outline-variant/20 bg-surface-container-low px-4 py-4">
        <p className="flex items-center gap-2 text-sm text-on-surface-variant">
          <span className="material-symbols-outlined text-[16px] text-primary">
            location_on
          </span>
          Đơn vị đang xử lý:
          <span className="font-semibold text-on-surface">
            {progress.current_dept_name}
          </span>
        </p>
      </div>

      <ol className="mt-5 space-y-3" role="list">
        {steps.map((step, index) => {
          const isLast = index === steps.length - 1

          return (
            <li
              key={step.number}
              role="listitem"
              data-status={step.status}
              className="relative flex gap-4 rounded-[1.25rem] border border-outline-variant/15 bg-surface-container-low px-4 py-4"
            >
              {!isLast && (
                <div
                  className={cn(
                    "absolute left-[31px] top-14 h-[calc(100%+0.75rem)] w-[2px]",
                    step.status === "completed" ? "bg-primary/25" : "bg-outline-variant/30",
                  )}
                />
              )}

              <div
                className={cn(
                  "relative z-10 flex h-11 w-11 shrink-0 items-center justify-center rounded-[1rem] text-sm font-semibold",
                  step.status === "completed" && "bg-primary text-on-primary",
                  step.status === "in_progress" && "bg-primary/10 text-primary ring-4 ring-primary/8",
                  step.status === "pending" && "bg-white text-on-surface-variant",
                )}
              >
                {step.status === "completed" ? (
                  <span className="material-symbols-outlined text-[18px]">check</span>
                ) : step.status === "in_progress" ? (
                  <span className="material-symbols-outlined text-[18px]">hourglass_top</span>
                ) : (
                  step.number
                )}
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-semibold text-on-surface">
                    {step.status === "in_progress"
                      ? `${progress.current_dept_name} đang xử lý`
                      : `Bước ${step.number}`}
                  </p>
                  <span
                    className={cn(
                      "rounded-full px-2.5 py-1 text-[11px] font-medium",
                      step.status === "completed" && "bg-primary/8 text-primary",
                      step.status === "in_progress" && "bg-amber-100 text-amber-700",
                      step.status === "pending" && "bg-white text-on-surface-variant",
                    )}
                  >
                    {step.status === "completed"
                      ? "Hoàn tất"
                      : step.status === "in_progress"
                        ? "Đang xử lý"
                        : "Chờ đến lượt"}
                  </span>
                </div>

                <p className="mt-2 text-sm text-on-surface-variant">
                  {step.status === "in_progress"
                    ? `Bước ${step.number}/${progress.total_steps}`
                    : step.status === "completed"
                      ? `Bước ${step.number} đã hoàn tất`
                      : `Bước ${step.number} chờ xử lý`}
                </p>
              </div>
            </li>
          )
        })}
      </ol>
    </div>
  )
}
