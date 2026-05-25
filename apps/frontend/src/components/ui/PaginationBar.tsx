import { ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/cn";

// ── Types ─────────────────────────────────────────────────────────────────────

interface PaginationBarProps {
  page: number;
  pages: number;
  onPageChange: (page: number) => void;
  className?: string;
}

// ── Helpers ───────────────────────────────────────────────────────────────────

/**
 * Builds the visible page number list with ellipsis markers ("...").
 * Always shows first, last, and up to 2 pages around current.
 */
function buildPageRange(current: number, total: number): (number | "...")[] {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1);
  }

  const pages: (number | "...")[] = [1];

  if (current > 3) pages.push("...");

  const start = Math.max(2, current - 1);
  const end = Math.min(total - 1, current + 1);

  for (let i = start; i <= end; i++) {
    pages.push(i);
  }

  if (current < total - 2) pages.push("...");

  pages.push(total);
  return pages;
}

// ── PageButton ────────────────────────────────────────────────────────────────

interface PageButtonProps {
  page: number;
  isActive: boolean;
  onClick: () => void;
}

function PageButton({ page, isActive, onClick }: PageButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium",
        "transition-colors border-0 cursor-pointer",
        isActive
          ? "bg-primary text-on-primary"
          : "bg-transparent text-on-surface-variant hover:bg-surface-container"
      )}
      aria-current={isActive ? "page" : undefined}
      aria-label={`Trang ${page}`}
    >
      {page}
    </button>
  );
}

// ── NavButton ─────────────────────────────────────────────────────────────────

interface NavButtonProps {
  direction: "prev" | "next";
  disabled: boolean;
  onClick: () => void;
}

function NavButton({ direction, disabled, onClick }: NavButtonProps) {
  const Icon = direction === "prev" ? ChevronLeft : ChevronRight;
  const label = direction === "prev" ? "Trang trước" : "Trang sau";

  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "w-8 h-8 rounded-full flex items-center justify-center",
        "transition-colors border-0 bg-transparent text-on-surface-variant",
        disabled ? "opacity-40 cursor-not-allowed" : "cursor-pointer hover:bg-surface-container"
      )}
      aria-label={label}
    >
      <Icon size={16} aria-hidden="true" />
    </button>
  );
}

// ── PaginationBar ─────────────────────────────────────────────────────────────

export function PaginationBar({
  page,
  pages,
  onPageChange,
  className,
}: PaginationBarProps) {
  if (pages <= 1) return null;

  const pageRange = buildPageRange(page, pages);

  return (
    <nav
      className={cn("flex justify-center items-center gap-1", className)}
      aria-label="Phân trang"
    >
      <NavButton
        direction="prev"
        disabled={page <= 1}
        onClick={() => onPageChange(page - 1)}
      />

      {pageRange.map((item, index) =>
        item === "..." ? (
          <span
            key={`ellipsis-${index}`}
            className="w-8 h-8 flex items-center justify-center text-sm text-on-surface-variant"
            aria-hidden="true"
          >
            …
          </span>
        ) : (
          <PageButton
            key={item}
            page={item}
            isActive={item === page}
            onClick={() => onPageChange(item)}
          />
        )
      )}

      <NavButton
        direction="next"
        disabled={page >= pages}
        onClick={() => onPageChange(page + 1)}
      />
    </nav>
  );
}
