// DEV1-MERGE: Dev1 can reuse this for SCR-STU-04 progress tracker with polling

import { cn } from "@/lib/cn";

// ── Types ─────────────────────────────────────────────────────────────────────

type StepStatus = "completed" | "active" | "pending";

interface TimelineStep {
  label: string;
  description?: string;
  timestamp?: string;
  status: StepStatus;
}

interface WorkflowTimelineProps {
  steps: TimelineStep[];
  className?: string;
}

// ── Step node styles ──────────────────────────────────────────────────────────

interface NodeStyle {
  background: string;
  ring?: string;
  border?: string;
  icon?: string;
}

function getNodeStyle(status: StepStatus): NodeStyle {
  switch (status) {
    case "completed":
      return {
        background: "var(--primary)",
        ring: "var(--surface-container-low)",
        icon: "✓",
      };
    case "active":
      return {
        background: "var(--secondary)",
        ring: "var(--surface-container-low)",
        icon: "●",
      };
    case "pending":
      return {
        background: "var(--surface-container-high)",
        border: "var(--outline-variant)",
        icon: "",
      };
  }
}

// ── Individual step ───────────────────────────────────────────────────────────

interface TimelineStepItemProps {
  step: TimelineStep;
  isLast: boolean;
}

function TimelineStepItem({ step, isLast }: TimelineStepItemProps) {
  const nodeStyle = getNodeStyle(step.status);
  const isCompleted = step.status === "completed";
  const isActive = step.status === "active";

  return (
    <div className={cn("relative pl-10", !isLast && "pb-8")}>
      {/* Node */}
      <div
        className={cn(
          "absolute left-0 top-0.5 w-6 h-6 rounded-full flex items-center justify-center",
          "text-xs font-bold"
        )}
        style={{
          background: nodeStyle.background,
          boxShadow:
            isCompleted || isActive
              ? `0 0 0 4px ${nodeStyle.ring ?? "transparent"}`
              : undefined,
          border: nodeStyle.border
            ? `2px solid ${nodeStyle.border}`
            : undefined,
          color:
            step.status === "pending"
              ? "var(--on-surface-variant)"
              : "var(--on-primary)",
        }}
        aria-label={`Bước: ${step.label} — ${step.status}`}
      >
        {nodeStyle.icon}
      </div>

      {/* Content */}
      <div>
        {step.timestamp && (
          <p
            className="text-xs font-bold uppercase tracking-widest"
            style={{ color: "var(--secondary)" }}
          >
            {step.timestamp}
          </p>
        )}

        <p
          className={cn(
            "font-bold mt-0.5",
            step.status === "pending" && "opacity-50"
          )}
          style={{ color: "var(--on-surface)" }}
        >
          {step.label}
        </p>

        {step.description && (
          <p
            className="text-sm mt-0.5"
            style={{ color: "var(--on-surface-variant)" }}
          >
            {step.description}
          </p>
        )}
      </div>
    </div>
  );
}

// ── WorkflowTimeline ──────────────────────────────────────────────────────────

export function WorkflowTimeline({ steps, className }: WorkflowTimelineProps) {
  return (
    <div className={cn("relative", className)}>
      {/* Vertical track */}
      {steps.length > 1 && (
        <div
          className="absolute left-2.5 top-2 bottom-2 w-1 rounded-full"
          style={{ background: "var(--surface-container-highest)" }}
          aria-hidden="true"
        />
      )}

      {/* Steps */}
      {steps.map((step, index) => (
        <TimelineStepItem
          key={`${step.label}-${index}`}
          step={step}
          isLast={index === steps.length - 1}
        />
      ))}
    </div>
  );
}
