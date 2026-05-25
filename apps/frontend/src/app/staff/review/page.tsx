"use client";

/**
 * SCR-STF-03 — Staff Review History (Read-Only Audit Trail).
 * Displays all documents the current user has processed.
 * Route: /staff/review
 *
 * Rewritten to Dev 1 design system: shadcn components, Tailwind color
 * classes, no inline style vars. Business logic preserved 100%.
 */

import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ClipboardCheck,
  CheckCircle2,
  XCircle,
  RotateCcw,
  ArrowRightLeft,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { vi } from "date-fns/locale";

import { fetchReviewHistory } from "@/services/documents";
import { getUserContext } from "@/lib/auth";
import type { ApprovalHistoryEntry, ApprovalAction } from "@/types";
import { cn } from "@/lib/cn";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

// ── Constants ──────────────────────────────────────────────────────────────────

const PAGE_SIZE = 15;
const ALL_FILTER = "ALL";

const STATUS_CHIP_OPTIONS = [
  { value: ALL_FILTER, label: "Tất cả" },
  { value: "APPROVED_FINAL", label: "APPROVED" },
  { value: "REJECTED", label: "REJECTED" },
  { value: "ROUTED_STEP_0", label: "VERIFIED" },
];

// ── Status → ApprovalAction mapping ───────────────────────────────────────────

function statusToAction(status: string): ApprovalAction {
  switch (status) {
    case "APPROVED_FINAL":
      return "APPROVED";
    case "REJECTED":
    case "INVALID_IMAGE_REJECTED":
      return "REJECTED";
    case "NEEDS_UPDATE":
      return "REQUEST_REVISION";
    default:
      return "VERIFIED";
  }
}

// ── Action icon / color helpers ────────────────────────────────────────────────

interface ActionConfig {
  icon: React.ReactNode;
  iconBg: string;
  badgeClass: string;
  label: string;
}

function getActionConfig(action: ApprovalAction): ActionConfig {
  switch (action) {
    case "APPROVED":
      return {
        icon: <CheckCircle2 size={16} className="text-emerald-700" />,
        iconBg: "bg-emerald-100",
        badgeClass: "bg-green-100 text-green-800",
        label: "Phê duyệt",
      };
    case "REJECTED":
      return {
        icon: <XCircle size={16} className="text-red-700" />,
        iconBg: "bg-red-100",
        badgeClass: "bg-red-100 text-red-800",
        label: "Từ chối",
      };
    case "REQUEST_REVISION":
      return {
        icon: <RotateCcw size={16} className="text-amber-700" />,
        iconBg: "bg-amber-100",
        badgeClass: "bg-amber-100 text-amber-800",
        label: "Yêu cầu bổ sung",
      };
    case "TRANSFERRED":
      return {
        icon: <ArrowRightLeft size={16} className="text-blue-700" />,
        iconBg: "bg-blue-100",
        badgeClass: "bg-blue-100 text-blue-800",
        label: "Chuyển tiếp",
      };
    default:
      return {
        icon: <CheckCircle2 size={16} className="text-primary" />,
        iconBg: "bg-primary/10",
        badgeClass: "bg-primary/10 text-primary",
        label: "Xác nhận",
      };
  }
}

// ── Skeleton ───────────────────────────────────────────────────────────────────

function SkeletonList() {
  return (
    <div className="space-y-3">
      {Array.from({ length: 6 }).map((_, i) => (
        <Skeleton key={i} className="h-20 rounded-xl" />
      ))}
    </div>
  );
}

// ── History row ────────────────────────────────────────────────────────────────

interface ReviewHistoryRowProps {
  doc: ApprovalHistoryEntry;
  actorName: string;
}

function ReviewHistoryRow({ doc, actorName }: ReviewHistoryRowProps) {
  const config = getActionConfig(doc.action);
  const timestamp = formatDistanceToNow(new Date(doc.created_at), {
    addSuffix: true,
    locale: vi,
  });

  return (
    <div className="bg-surface-container-lowest rounded-xl shadow-ambient p-4 flex gap-4 items-start">
      {/* Colored icon circle */}
      <div
        className={cn(
          "w-9 h-9 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5",
          config.iconBg
        )}
      >
        {config.icon}
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <p className="font-headline font-semibold text-sm text-on-surface truncate">
            {doc.actor_name}
          </p>
          <span
            className={cn(
              "inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium",
              config.badgeClass
            )}
          >
            {config.label}
          </span>
        </div>
        <div className="flex items-center gap-2 mt-1">
          <p className="text-xs text-on-surface-variant font-body">
            {actorName}
          </p>
          <span className="text-on-surface-variant/40 text-xs">·</span>
          <p className="text-xs text-on-surface-variant font-body">{timestamp}</p>
        </div>
        {doc.comment && (
          <p className="text-xs text-on-surface-variant italic mt-1 font-body">
            &ldquo;{doc.comment}&rdquo;
          </p>
        )}
      </div>
    </div>
  );
}

// ── Pagination ─────────────────────────────────────────────────────────────────

interface PaginationProps {
  page: number;
  totalPages: number;
  onPageChange: (p: number) => void;
}

function Pagination({ page, totalPages, onPageChange }: PaginationProps) {
  const pages = Array.from({ length: totalPages }, (_, i) => i + 1);
  const showPages = pages.filter(
    (p) => p === 1 || p === totalPages || Math.abs(p - page) <= 1
  );

  return (
    <div className="flex items-center justify-center gap-1">
      <Button
        variant="ghost"
        size="sm"
        onClick={() => onPageChange(page - 1)}
        disabled={page === 1}
        aria-label="Trang trước"
      >
        <ChevronLeft size={16} />
      </Button>

      {showPages.map((p, idx) => {
        const prev = showPages[idx - 1];
        const showEllipsis = prev !== undefined && p - prev > 1;
        return (
          <span key={p} className="flex items-center gap-1">
            {showEllipsis && (
              <span className="text-xs text-on-surface-variant px-1">…</span>
            )}
            <button
              onClick={() => onPageChange(p)}
              className={cn(
                "w-8 h-8 rounded-lg text-sm font-body transition-colors",
                p === page
                  ? "bg-primary text-on-primary"
                  : "text-on-surface-variant hover:bg-surface-container"
              )}
            >
              {p}
            </button>
          </span>
        );
      })}

      <Button
        variant="ghost"
        size="sm"
        onClick={() => onPageChange(page + 1)}
        disabled={page === totalPages}
        aria-label="Trang sau"
      >
        <ChevronRight size={16} />
      </Button>
    </div>
  );
}

// ── Empty / Error states ───────────────────────────────────────────────────────

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center py-20 rounded-2xl gap-4 bg-surface-container-low">
      <div className="w-14 h-14 rounded-full bg-surface-container-high flex items-center justify-center">
        <ClipboardCheck size={24} className="text-on-surface-variant" />
      </div>
      <div className="text-center">
        <p className="text-base font-headline font-semibold text-on-surface">
          Chưa có hồ sơ nào được xử lý
        </p>
        <p className="text-sm text-on-surface-variant mt-1 font-body">
          Các hồ sơ bạn phê duyệt hoặc từ chối sẽ hiển thị ở đây
        </p>
      </div>
    </div>
  );
}

function ErrorState() {
  return (
    <Card className="rounded-xl shadow-ambient">
      <CardContent className="p-8 text-center">
        <p className="font-headline font-semibold text-on-surface">
          Không thể tải lịch sử xử lý
        </p>
        <p className="text-sm text-on-surface-variant mt-1 font-body">
          Vui lòng thử tải lại trang
        </p>
      </CardContent>
    </Card>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function StaffReviewHistoryPage() {
  const me = getUserContext();
  const [activeFilter, setActiveFilter] = useState<string>(ALL_FILTER);
  const [page, setPage] = useState(1);

  const { data: rawData, isLoading, isError } = useQuery({
    queryKey: ["review-history"],
    queryFn: () => fetchReviewHistory(),
  });

  // Client-side filter by action chip
  const filtered = useMemo(() => {
    const items = rawData?.items ?? [];

    if (activeFilter === ALL_FILTER) return items;
    if (activeFilter === "APPROVED_FINAL") {
      return items.filter((d: ApprovalHistoryEntry) => d.action === "APPROVED");
    }
    if (activeFilter === "REJECTED") {
      return items.filter((d: ApprovalHistoryEntry) => d.action === "REJECTED");
    }
    if (activeFilter === "ROUTED_STEP_0") {
      return items.filter(
        (d: ApprovalHistoryEntry) =>
          !["APPROVED", "REJECTED"].includes(d.action)
      );
    }
    return items;
  }, [rawData?.items, activeFilter]);

  // Pagination
  const totalPages = Math.ceil(filtered.length / PAGE_SIZE);
  const paginated = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  function handleFilterChange(value: string) {
    setActiveFilter(value);
    setPage(1);
  }

  const actorName = me?.full_name ?? me?.email ?? "";

  return (
    <div className="max-w-3xl mx-auto px-6 py-8 space-y-6">
      {/* ── Page header ──────────────────────────────────────────────────── */}
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
          <ClipboardCheck size={20} />
        </div>
        <div>
          <h1 className="font-headline text-2xl font-black text-on-surface tracking-tight">
            Lịch sử xử lý
          </h1>
          <p className="text-sm font-body text-on-surface-variant mt-0.5">
            Hồ sơ bạn đã giải quyết
          </p>
        </div>
      </div>

      {/* ── Filter chips ─────────────────────────────────────────────────── */}
      <div className="flex gap-2 flex-wrap">
        {STATUS_CHIP_OPTIONS.map((opt) => (
          <button
            key={opt.value}
            onClick={() => handleFilterChange(opt.value)}
            className={cn(
              "px-3 py-1.5 rounded-full text-sm font-body transition-colors",
              activeFilter === opt.value
                ? "bg-primary text-on-primary"
                : "bg-surface-container-lowest text-on-surface-variant hover:bg-surface-container"
            )}
          >
            {opt.label}
          </button>
        ))}
      </div>

      {/* ── Content ──────────────────────────────────────────────────────── */}
      {isLoading ? (
        <SkeletonList />
      ) : isError ? (
        <ErrorState />
      ) : paginated.length === 0 ? (
        <EmptyState />
      ) : (
        <>
          {/* Result count row */}
          <div className="flex items-center justify-between">
            <p className="text-xs font-body font-semibold uppercase tracking-wider text-on-surface-variant">
              {filtered.length} hồ sơ
            </p>
          </div>

          {/* History list */}
          <div className="space-y-3">
            {paginated.map((doc) => (
              <ReviewHistoryRow
                key={doc.id}
                doc={doc}
                actorName={actorName}
              />
            ))}
          </div>
        </>
      )}

      {/* ── Pagination ───────────────────────────────────────────────────── */}
      {totalPages > 1 && (
        <Pagination
          page={page}
          totalPages={totalPages}
          onPageChange={setPage}
        />
      )}
    </div>
  );
}
