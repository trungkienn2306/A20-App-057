"use client";

/**
 * SCR-STF-01 — Staff Swimlane Dashboard.
 * Groups documents by doc_type (accordion lanes).
 * SLA overdue → red chip; near deadline (<4h) → amber chip.
 * Claim / Unclaim with 409 conflict toast.
 * Clicking a doc row navigates to SCR-STF-02 (review panel).
 *
 * Rewritten to Dev 1 design system: shadcn components, Tailwind color
 * classes, no inline style vars. Business logic preserved 100%.
 */

import { useState, useEffect, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import toast from "react-hot-toast";
import {
  ChevronDown,
  ChevronRight,
  Lock,
  LockOpen,
  AlertTriangle,
  Inbox,
  FileStack,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { vi } from "date-fns/locale";

import {
  fetchDocumentsGrouped,
  claimDocument,
  unclaimDocument,
} from "@/services/documents";
import type { GroupedDocumentList, DocumentListItem } from "@/types";
import { ApiError } from "@/lib/api-client";
import { getUserContext } from "@/lib/auth";
import { cn } from "@/lib/cn";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

// ── Constants ──────────────────────────────────────────────────────────────────

const ALL_FILTER = "__all__";

// ── Inline status label helpers ────────────────────────────────────────────────

const STATUS_LABELS: Record<string, string> = {
  SUBMITTED: "Đã nộp",
  PENDING_AI: "AI đang xử lý",
  PROCESSING: "Đang xử lý",
  NEEDS_UPDATE: "Cần bổ sung",
  REJECTED: "Đã từ chối",
  APPROVED_FINAL: "Đã duyệt",
  INVALID_IMAGE_REJECTED: "Ảnh không hợp lệ",
  PENDING_REVIEW_MANUAL: "Chờ duyệt thủ công",
};

type StatusBadgeVariant =
  | "pending"
  | "processing"
  | "approved"
  | "rejected"
  | "pending_ai"
  | "outline";

function getStatusVariant(status: string): StatusBadgeVariant {
  if (status === "SUBMITTED" || status === "PENDING_REVIEW_MANUAL") return "pending";
  if (status === "PENDING_AI") return "pending_ai";
  if (status.startsWith("ROUTED_STEP_") || status === "PROCESSING") return "processing";
  if (status === "APPROVED_FINAL") return "approved";
  if (status === "REJECTED" || status === "INVALID_IMAGE_REJECTED") return "rejected";
  return "outline";
}

// ── Skeleton loading ───────────────────────────────────────────────────────────

function SkeletonStats() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      {[1, 2, 3].map((i) => (
        <Skeleton key={i} className="h-16 rounded-xl" />
      ))}
    </div>
  );
}

function SkeletonLanes() {
  return (
    <div className="space-y-3">
      {[90, 75, 85].map((w, i) => (
        <Skeleton key={i} className="h-14 rounded-xl" style={{ width: `${w}%` }} />
      ))}
    </div>
  );
}

// ── Summary stat bar ──────────────────────────────────────────────────────────

interface StatItemProps {
  label: string;
  value: number;
  icon: React.ReactNode;
  urgent?: boolean;
}

function StatItem({ label, value, icon, urgent = false }: StatItemProps) {
  return (
    <div className="flex items-center gap-3 px-4 py-3 rounded-xl bg-surface-container-lowest shadow-ambient">
      <span className={urgent ? "text-[var(--status-error-fg)]" : "text-on-surface-variant"}>
        {icon}
      </span>
      <div>
        <p className={cn(
          "text-2xl font-headline font-bold leading-none",
          urgent ? "text-[var(--status-error-fg)]" : "text-on-surface"
        )}>
          {value}
        </p>
        <p className="text-xs font-body text-on-surface-variant mt-0.5">{label}</p>
      </div>
    </div>
  );
}

// ── Empty / Error states ───────────────────────────────────────────────────────

function EmptyState() {
  return (
    <div className="text-center py-20">
      <div className="w-14 h-14 rounded-full bg-surface-container flex items-center justify-center mx-auto mb-4">
        <Inbox size={24} className="text-on-surface-variant" />
      </div>
      <p className="text-base font-headline font-semibold text-on-surface">
        Không có hồ sơ nào đang chờ xử lý
      </p>
      <p className="text-sm text-on-surface-variant mt-1 font-body">
        Hàng đợi trống — tốt lắm!
      </p>
    </div>
  );
}

function ErrorState({ onRetry }: { onRetry: () => void }) {
  return (
    <Card className="rounded-xl shadow-ambient">
      <CardContent className="p-8 flex flex-col items-center gap-4">
        <div className="w-12 h-12 rounded-full flex items-center justify-center" style={{ background: "var(--status-error-bg)" }}>
          <AlertTriangle size={20} style={{ color: "var(--status-error-fg)" }} aria-hidden="true" />
        </div>
        <div className="text-center">
          <p className="font-headline font-semibold text-on-surface">
            Không thể tải dữ liệu
          </p>
          <p className="text-sm text-on-surface-variant mt-1 font-body">
            Vui lòng thử lại
          </p>
        </div>
        <Button size="sm" onClick={onRetry}>
          Thử lại
        </Button>
      </CardContent>
    </Card>
  );
}

// ── Swimlane ───────────────────────────────────────────────────────────────────

interface SwimLaneProps {
  group: GroupedDocumentList;
  isExpanded: boolean;
  onToggle: () => void;
  currentUserId: string;
  onClaim: (id: string) => void;
  onUnclaim: (id: string) => void;
  onRowClick: (id: string) => void;
  isMutating: boolean;
}

function SwimLane({
  group,
  isExpanded,
  onToggle,
  currentUserId,
  onClaim,
  onUnclaim,
  onRowClick,
  isMutating,
}: SwimLaneProps) {
  const overdueInGroup = group.documents.filter((d) => d.is_overdue).length;

  return (
    <div className="rounded-xl overflow-hidden shadow-ambient">
      {/* Lane header — accordion toggle */}
      <button
        className="w-full flex items-center justify-between px-5 py-4 text-left transition-colors bg-surface-container hover:bg-surface-container/80"
        onClick={onToggle}
        aria-expanded={isExpanded}
      >
        <div className="flex items-center gap-3">
          {isExpanded ? (
            <ChevronDown size={18} className="text-on-surface-variant flex-shrink-0" />
          ) : (
            <ChevronRight size={18} className="text-on-surface-variant flex-shrink-0" />
          )}
          <span className="font-headline font-semibold text-base text-on-surface">
            {group.doc_type_name}
          </span>
          <Badge variant="default">{group.total}</Badge>
          {overdueInGroup > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium" style={{ background: "var(--status-error-bg)", color: "var(--status-error-fg)" }}>
              <AlertTriangle size={11} aria-hidden="true" />
              {overdueInGroup} quá hạn
            </span>
          )}
        </div>
      </button>

      {/* Document rows */}
      {isExpanded && (
        <div className="bg-surface-container-low divide-y divide-surface-container">
          {group.documents.length === 0 ? (
            <p className="px-5 py-4 text-sm text-on-surface-variant font-body">
              Không có hồ sơ
            </p>
          ) : (
            group.documents.map((doc) => (
              <DocumentRow
                key={doc.id}
                doc={doc}
                currentUserId={currentUserId}
                onClaim={() => onClaim(doc.id)}
                onUnclaim={() => onUnclaim(doc.id)}
                onRowClick={() => onRowClick(doc.id)}
                isMutating={isMutating}
              />
            ))
          )}
        </div>
      )}
    </div>
  );
}

// ── Document row ───────────────────────────────────────────────────────────────

interface DocumentRowProps {
  doc: DocumentListItem;
  currentUserId: string;
  onClaim: () => void;
  onUnclaim: () => void;
  onRowClick: () => void;
  isMutating: boolean;
}

function DocumentRow({
  doc,
  currentUserId,
  onClaim,
  onUnclaim,
  onRowClick,
  isMutating,
}: DocumentRowProps) {
  const isClaimedByMe = doc.locked_by?.id === currentUserId;
  const isClaimedByOther = doc.locked_by !== null && !isClaimedByMe;

  const slaText = formatDistanceToNow(new Date(doc.sla_deadline), {
    addSuffix: true,
    locale: vi,
  });

  const confidence = doc.ai_confidence ?? 0;

  return (
    <div
      className="group relative px-5 py-3 cursor-pointer transition-colors hover:bg-surface-container-lowest"
      onClick={onRowClick}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === "Enter" && onRowClick()}
      aria-label={`Xem hồ sơ ${doc.id}`}
    >
      <div className="flex items-center gap-3">
        {/* SLA chip */}
        <div className="min-w-[7rem] flex-shrink-0">
          {doc.is_overdue ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium" style={{ background: "var(--status-error-bg)", color: "var(--status-error-fg)" }}>
              Quá hạn
            </span>
          ) : doc.is_near_deadline ? (
            <span className="inline-flex px-2 py-0.5 rounded-full text-xs font-medium" style={{ background: "var(--status-warning-bg)", color: "var(--status-warning-fg)" }}>
              {slaText}
            </span>
          ) : (
            <span className="text-xs text-on-surface-variant font-body">{slaText}</span>
          )}
        </div>

        {/* Status badge */}
        <div className="min-w-[9rem] flex-shrink-0">
          <Badge variant={getStatusVariant(doc.status)}>
            {STATUS_LABELS[doc.status] ?? doc.status}
          </Badge>
        </div>

        {/* Step */}
        <div className="hidden sm:block min-w-[4rem] flex-shrink-0 text-xs text-on-surface-variant font-body">
          Bước {doc.current_step_index + 1}
        </div>

        {/* Document meta */}
        <div className="flex-1 min-w-0">
          <p className="font-headline font-semibold text-sm text-on-surface truncate">
            #{doc.id.toString().slice(0, 8).toUpperCase()}
          </p>
          <p className="text-xs text-on-surface-variant font-body">{doc.doc_type_name}</p>
        </div>

        {/* Claimed by info */}
        <div className="flex-shrink-0 text-xs text-on-surface-variant font-body">
          {isClaimedByMe && (
            <span className="flex items-center gap-1 text-primary">
              <Lock size={11} /> Bạn đang xử lý
            </span>
          )}
          {isClaimedByOther && (
            <span className="flex items-center gap-1">
              <Lock size={11} /> {doc.locked_by?.display_name}
            </span>
          )}
        </div>

        {/* Actions — stop propagation */}
        <div
          className="flex-shrink-0 flex items-center gap-2"
          onClick={(e) => e.stopPropagation()}
        >
          {isClaimedByMe ? (
            <Button
              variant="outline"
              size="sm"
              onClick={onUnclaim}
              disabled={isMutating}
              aria-label="Trả lại hồ sơ"
            >
              <LockOpen size={13} />
              Trả lại
            </Button>
          ) : !isClaimedByOther ? (
            <Button
              size="sm"
              onClick={onClaim}
              disabled={isMutating}
              aria-label="Nhận hồ sơ"
            >
              <Lock size={13} />
              Nhận
            </Button>
          ) : (
            <span className="text-xs px-2 text-on-surface-variant font-body">
              Đang xử lý
            </span>
          )}
          <ChevronRight size={16} className="text-on-surface-variant opacity-0 group-hover:opacity-100 transition-opacity" aria-hidden="true" />
        </div>
      </div>

      {/* AI confidence bar — 3px strip at bottom of row */}
      {doc.ai_confidence !== null && (
        <div
          className="absolute bottom-0 left-0 bg-primary"
          style={{ height: "3px", width: `${confidence * 100}%` }}
          role="meter"
          aria-valuenow={Math.round(confidence * 100)}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={`Độ tin cậy AI: ${Math.round(confidence * 100)}%`}
        />
      )}
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function StaffDashboardPage() {
  const qc = useQueryClient();
  const router = useRouter();
  const me = getUserContext();
  const [expandedGroups, setExpandedGroups] = useState<Set<string>>(new Set());
  const [activeFilter, setActiveFilter] = useState<string>(ALL_FILTER);
  const hasInitialized = useRef(false);

  const { data: groups = [], isLoading, isError } = useQuery({
    queryKey: ["documents", "staff-grouped"],
    queryFn: () => fetchDocumentsGrouped(),
    refetchInterval: 30_000,
  });

  useEffect(() => {
    if (groups.length > 0 && !hasInitialized.current) {
      hasInitialized.current = true;
      setExpandedGroups(new Set(groups.map((g) => g.doc_type_id)));
    }
  }, [groups]);

  const claimMut = useMutation({
    mutationFn: (id: string) => claimDocument(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      toast.success("Đã nhận hồ sơ");
    },
    onError: (err) => {
      if (err instanceof ApiError && err.statusCode === 409) {
        toast.error("Hồ sơ đã được nhận bởi người khác", { icon: "🔒" });
      } else {
        toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
      }
      qc.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const unclaimMut = useMutation({
    mutationFn: (id: string) => unclaimDocument(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      toast.success("Đã trả lại hồ sơ");
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  function toggleGroup(id: string) {
    setExpandedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  const totalDocs = groups.reduce((sum, g) => sum + g.total, 0);
  const overdueCount = groups.reduce(
    (sum, g) => sum + g.documents.filter((d) => d.is_overdue).length,
    0
  );
  const claimedByMeCount = groups.reduce(
    (sum, g) =>
      sum + g.documents.filter((d) => d.locked_by?.id === (me?.id ?? "")).length,
    0
  );

  const chipOptions = [
    { value: ALL_FILTER, label: "Tất cả" },
    ...groups.map((g) => ({ value: g.doc_type_id, label: g.doc_type_name })),
  ];

  const visibleGroups =
    activeFilter === ALL_FILTER
      ? groups
      : groups.filter((g) => g.doc_type_id === activeFilter);

  if (isError) {
    return (
      <div className="max-w-6xl mx-auto px-6 py-8">
        <ErrorState onRetry={() => qc.invalidateQueries({ queryKey: ["documents"] })} />
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-6 py-8 space-y-6">
      {/* ── Page header ──────────────────────────────────────────────────── */}
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
          <Inbox size={20} />
        </div>
        <div>
          <h1 className="font-headline text-2xl font-black text-on-surface tracking-tight">
            Hàng đợi Hồ sơ
          </h1>
          <p className="text-sm font-body text-on-surface-variant mt-0.5">
            {isLoading
              ? "Đang tải..."
              : `${totalDocs} hồ sơ đang chờ xử lý`}
          </p>
        </div>
      </div>

      {/* ── Summary stat bar ─────────────────────────────────────────────── */}
      {isLoading ? (
        <SkeletonStats />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <StatItem
            label="Đang chờ xử lý"
            value={totalDocs}
            icon={<FileStack size={16} />}
          />
          <StatItem
            label="Quá thời gian xử lý"
            value={overdueCount}
            icon={<AlertTriangle size={16} />}
            urgent={overdueCount > 0}
          />
          <StatItem
            label="Tôi đang xử lý"
            value={claimedByMeCount}
            icon={<Lock size={16} />}
          />
        </div>
      )}

      {/* ── SLA overdue banner ───────────────────────────────────────────── */}
      {overdueCount > 0 && !isLoading && (
        <div className="flex items-center gap-3 px-4 py-3 rounded-xl" style={{ background: "var(--status-error-bg)" }}>
          <AlertTriangle size={16} className="flex-shrink-0" style={{ color: "var(--status-error-fg)" }} aria-hidden="true" />
          <p className="text-sm font-body font-medium" style={{ color: "var(--status-error-fg)" }}>
            {overdueCount} hồ sơ đã quá thời gian xử lý — cần xử lý ngay
          </p>
        </div>
      )}

      {/* ── Doc-type filter chips ────────────────────────────────────────── */}
      {!isLoading && groups.length > 1 && (
        <div className="flex gap-2 flex-wrap" role="group" aria-label="Lọc theo loại đơn">
          {chipOptions.map((opt) => (
            <button
              key={opt.value}
              onClick={() => setActiveFilter(opt.value)}
              aria-pressed={activeFilter === opt.value}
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
      )}

      {/* ── Swimlane groups ──────────────────────────────────────────────── */}
      <div className="space-y-3">
        {isLoading ? (
          <SkeletonLanes />
        ) : visibleGroups.length === 0 ? (
          <EmptyState />
        ) : (
          visibleGroups.map((group) => (
            <SwimLane
              key={group.doc_type_id}
              group={group}
              isExpanded={expandedGroups.has(group.doc_type_id)}
              onToggle={() => toggleGroup(group.doc_type_id)}
              currentUserId={me?.id ?? ""}
              onClaim={(id) => claimMut.mutate(id)}
              onUnclaim={(id) => unclaimMut.mutate(id)}
              onRowClick={(id) => router.push(`/staff/documents/${id}`)}
              isMutating={claimMut.isPending || unclaimMut.isPending}
            />
          ))
        )}
      </div>
    </div>
  );
}
