"use client";

/**
 * StudentSISPanel — displays student academic context from SIS adapter.
 *
 * Shown in the staff document review page alongside the document viewer.
 * Fetches data via GET /integrations/mock/student-sis/{student_id}.
 *
 * Design rules:
 * - Error = collapse quietly (staff can still review without SIS)
 * - Warnings (debt, attendance, academic) highlighted in amber/red
 * - SUSPENDED status shown as destructive badge
 */

import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  GraduationCap,
  Phone,
  Mail,
  BookOpen,
  TrendingUp,
  Database,
} from "lucide-react";

import { fetchStudentSIS } from "@/services/integrations";
import type { SISStudentProfile } from "@/types/integrations";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/cn";

// ── Types ─────────────────────────────────────────────────────────────────────

interface StudentSISPanelProps {
  /** String student_id from the document's associated user (e.g. "SV2021001") */
  studentId: string;
  /** Extra CSS class on the wrapper */
  className?: string;
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function enrollmentBadgeVariant(
  status: SISStudentProfile["enrollment_status"]
): "default" | "secondary" | "error" | "outline" {
  if (status === "SUSPENDED") return "error";
  if (status === "GRADUATED") return "secondary";
  return "default";
}

function formatVnd(amount: number): string {
  return new Intl.NumberFormat("vi-VN", {
    style: "currency",
    currency: "VND",
    maximumFractionDigits: 0,
  }).format(amount);
}

// ── Sub-components ────────────────────────────────────────────────────────────

function WarningRow({ label, value }: { label: string; value: boolean }) {
  if (!value) return null;
  return (
    <div className="flex items-center gap-2 text-sm text-amber-700 dark:text-amber-400">
      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
      <span>{label}</span>
    </div>
  );
}

function InfoRow({
  icon,
  label,
  value,
  className,
}: {
  icon: React.ReactNode;
  label: string;
  value: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex items-start gap-2 text-sm", className)}>
      <span className="mt-0.5 text-muted-foreground shrink-0">{icon}</span>
      <div className="min-w-0">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="font-medium truncate">{value}</p>
      </div>
    </div>
  );
}

// ── Loading skeleton ──────────────────────────────────────────────────────────

function SISPanelSkeleton() {
  return (
    <div className="space-y-3 p-4">
      <Skeleton className="h-4 w-32" />
      <Skeleton className="h-3 w-48" />
      <Skeleton className="h-3 w-40" />
      <Skeleton className="h-3 w-36" />
    </div>
  );
}

// ── Main component ────────────────────────────────────────────────────────────

export function StudentSISPanel({ studentId, className }: StudentSISPanelProps) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["sis-student", studentId],
    queryFn: () => fetchStudentSIS(studentId),
    staleTime: 5 * 60 * 1000, // 5 min — matches backend SIS cache TTL
    retry: 1,
    enabled: Boolean(studentId),
  });

  if (isLoading) {
    return (
      <div className={cn("rounded-lg border bg-card", className)}>
        <div className="px-4 pt-4 pb-2 border-b">
          <p className="text-sm font-semibold flex items-center gap-2">
            <GraduationCap className="h-4 w-4 text-primary" />
            Thông tin sinh viên (SIS)
          </p>
        </div>
        <SISPanelSkeleton />
      </div>
    );
  }

  if (isError || !data) {
    return (
      <div
        className={cn(
          "rounded-lg border bg-card px-4 py-3 text-sm text-muted-foreground",
          className
        )}
      >
        <span className="flex items-center gap-2">
          <Database className="h-4 w-4" />
          Không thể tải thông tin SIS
        </span>
      </div>
    );
  }

  const hasWarnings =
    data.tuition_debt > 0 || data.attendance_violation || data.academic_warning;

  return (
    <div className={cn("rounded-lg border bg-card overflow-hidden", className)}>
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b bg-muted/30">
        <p className="text-sm font-semibold flex items-center gap-2">
          <GraduationCap className="h-4 w-4 text-primary" />
          Thông tin sinh viên (SIS)
        </p>
        <div className="flex items-center gap-2">
          {data.cached && (
            <Badge variant="outline" className="text-xs">
              cache
            </Badge>
          )}
          <Badge variant={enrollmentBadgeVariant(data.enrollment_status)} className="text-xs">
            {data.enrollment_status}
          </Badge>
        </div>
      </div>

      {/* Content */}
      <div className="p-4 space-y-3">
        {/* Core info */}
        <div className="space-y-2.5">
          <InfoRow
            icon={<GraduationCap className="h-3.5 w-3.5" />}
            label="Mã số sinh viên"
            value={data.student_id}
          />
          <InfoRow
            icon={<BookOpen className="h-3.5 w-3.5" />}
            label="Ngành / Khoa"
            value={`${data.major} — ${data.faculty}`}
          />
          <InfoRow
            icon={<TrendingUp className="h-3.5 w-3.5" />}
            label="GPA / Khóa"
            value={`${data.gpa.toFixed(2)} / ${data.intake_year}`}
          />
          {data.email && (
            <InfoRow
              icon={<Mail className="h-3.5 w-3.5" />}
              label="Email"
              value={data.email}
            />
          )}
          {data.phone && (
            <InfoRow
              icon={<Phone className="h-3.5 w-3.5" />}
              label="Điện thoại"
              value={data.phone}
            />
          )}
        </div>

        {/* Warnings */}
        {hasWarnings && (
          <div className="rounded-md bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-900 p-3 space-y-1.5">
            {data.tuition_debt > 0 && (
              <div className="flex items-center gap-2 text-sm text-amber-700 dark:text-amber-400">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                <span>Nợ học phí: {formatVnd(data.tuition_debt)}</span>
              </div>
            )}
            <WarningRow label="Vi phạm chuyên cần" value={data.attendance_violation} />
            <WarningRow label="Cảnh báo học vụ" value={data.academic_warning} />
          </div>
        )}

        {/* Source badge */}
        <p className="text-xs text-muted-foreground">
          Nguồn:{" "}
          <span className="font-mono">{data.source === "mock" ? "Mock SIS" : "Real SIS API"}</span>
        </p>
      </div>
    </div>
  );
}
