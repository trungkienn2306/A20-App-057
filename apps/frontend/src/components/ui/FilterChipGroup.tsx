import { cn } from "@/lib/cn";

// ── Types ─────────────────────────────────────────────────────────────────────

interface ChipOption {
  label: string;
  value: string;
}

interface FilterChipGroupProps {
  options: ChipOption[];
  value: string;
  onChange: (value: string) => void;
  className?: string;
}

// ── FilterChipGroup ───────────────────────────────────────────────────────────

export function FilterChipGroup({
  options,
  value,
  onChange,
  className,
}: FilterChipGroupProps) {
  return (
    <div
      className={cn("flex flex-wrap gap-2", className)}
      role="group"
      aria-label="Bộ lọc"
    >
      {options.map((option) => {
        const isSelected = option.value === value;

        return (
          <button
            key={option.value}
            type="button"
            onClick={() => onChange(option.value)}
            className={cn(
              "px-3 py-1 rounded-lg text-sm font-medium",
              "transition-colors cursor-pointer border-0",
              isSelected
                ? "text-white"
                : "hover:bg-[var(--surface-container-highest)]"
            )}
            style={{
              background: isSelected
                ? "var(--primary)"
                : "var(--surface-container-high)",
              color: isSelected
                ? "var(--on-primary)"
                : "var(--on-surface-variant)",
              transitionDuration: "var(--duration-normal)",
              transitionTimingFunction: "var(--ease-out)",
            }}
            aria-pressed={isSelected}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
