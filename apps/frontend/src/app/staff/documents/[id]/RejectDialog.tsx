"use client";

/**
 * RejectDialog — Staff action: Từ chối / Yêu cầu bổ sung hồ sơ.
 *
 * Ground Truth §5.2: LUÔN đọc on_reject config từ workflow_steps.
 * Hiển thị routing preview (amber box) trước khi staff xác nhận.
 * Comment bắt buộc min 10 ký tự (SRS requirement).
 *
 * on_reject defaults: { action: 'TERMINAL_REJECT', reason_required: true }
 */

import { useEffect, useRef } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { X, AlertTriangle } from "lucide-react";
import type { ApprovalAction, WorkflowStep, OnRejectConfig } from "@/types";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/cn";

// ── On-reject routing description ─────────────────────────────────────────────

function getRejectRouteDescription(
  onReject: OnRejectConfig,
  workflowSteps: WorkflowStep[]
): string {
  switch (onReject.action) {
    case "RETURN_TO_STUDENT":
      return "📤 Hồ sơ sẽ được trả về sinh viên để bổ sung tài liệu (NEEDS_UPDATE)";
    case "ROUTE_TO_STEP": {
      const idx = onReject.target_step_index ?? 0;
      const target = workflowSteps[idx];
      const deptName = target?.dept_name ?? `Bước ${idx + 1}`;
      return `🔄 Hồ sơ sẽ quay về: ${deptName} (Bước ${idx + 1} trong quy trình)`;
    }
    case "ROUTE_TO_DEPT":
      return "🏢 Hồ sơ sẽ được chuyển đến phòng ban xử lý đặc biệt";
    case "TERMINAL_REJECT":
    default:
      return "🔴 Hồ sơ sẽ bị HỦY VĨNH VIỄN — không thể khôi phục";
  }
}

// ── Zod schema ────────────────────────────────────────────────────────────────

const commentSchema = z.object({
  comment: z
    .string()
    .min(10, "Lý do cần ít nhất 10 ký tự")
    .max(2000, "Tối đa 2000 ký tự"),
});

type FormValues = z.infer<typeof commentSchema>;

// ── Component ─────────────────────────────────────────────────────────────────

interface Props {
  title: string;
  action: ApprovalAction;
  isPending: boolean;
  /** Current workflow step's on_reject config — read from doc_type.workflow_steps[current_step_index] */
  onRejectConfig?: OnRejectConfig;
  /** Full workflow steps array — needed to resolve ROUTE_TO_STEP dept names */
  workflowSteps?: WorkflowStep[];
  onSubmit: (comment: string) => void;
  onClose: () => void;
}

export function RejectDialog({
  title,
  action,
  isPending,
  onRejectConfig,
  workflowSteps = [],
  onSubmit,
  onClose,
}: Props) {
  const firstInputRef = useRef<HTMLTextAreaElement | null>(null);

  // Default: TERMINAL_REJECT with required reason
  const effectiveOnReject: OnRejectConfig = onRejectConfig ?? {
    action: "TERMINAL_REJECT",
    reason_required: true,
  };

  const isTerminalReject = effectiveOnReject.action === "TERMINAL_REJECT";
  const isRejectAction = action === "REJECTED";

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(
      // If reason not required, allow empty comment
      effectiveOnReject.reason_required
        ? commentSchema
        : z.object({ comment: z.string().max(2000).optional() })
    ),
    defaultValues: { comment: "" },
  });

  const { ref: formRef, ...rest } = register("comment");

  function handleValid({ comment }: FormValues) {
    onSubmit(comment ?? "");
  }

  // Focus textarea on mount
  useEffect(() => {
    firstInputRef.current?.focus();
  }, []);

  // Escape key closes
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const routeDescription = getRejectRouteDescription(effectiveOnReject, workflowSteps);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="w-full max-w-md p-6 bg-surface-container-lowest rounded-2xl shadow-ambient-lg">
        {/* Header */}
        <div className="flex items-start justify-between mb-4">
          <div className="flex items-start gap-3">
            <div
              className={cn(
                "flex-shrink-0 w-9 h-9 rounded-full flex items-center justify-center mt-0.5",
                isTerminalReject ? "bg-red-100" : "bg-amber-100"
              )}
            >
              <AlertTriangle
                size={16}
                className={isTerminalReject ? "text-red-600" : "text-amber-600"}
              />
            </div>
            <div>
              <h2 className="text-base font-semibold font-headline text-on-surface">
                {title}
              </h2>
              <p className="text-xs mt-1 text-on-surface-variant">
                {effectiveOnReject.reason_required
                  ? "Lý do bắt buộc — sẽ hiển thị trong lịch sử hồ sơ"
                  : "Lý do không bắt buộc — tuỳ chọn thêm ghi chú"}
              </p>
            </div>
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="h-7 w-7 p-0 rounded-lg flex-shrink-0"
            onClick={onClose}
            disabled={isPending}
            aria-label="Đóng"
          >
            <X size={16} />
          </Button>
        </div>

        {/* Routing preview — Ground Truth §5.2: LUÔN hiển thị hành động sẽ xảy ra */}
        <div
          className={cn(
            "rounded-lg border p-3 text-sm mb-4",
            isTerminalReject
              ? "bg-red-50 border-red-200"
              : "bg-amber-50 border-amber-200"
          )}
        >
          <p
            className={cn(
              "font-semibold text-xs uppercase tracking-wide mb-1",
              isTerminalReject ? "text-red-700" : "text-amber-700"
            )}
          >
            ⚠️ Hành động sau khi từ chối:
          </p>
          <p className={cn("text-sm", isTerminalReject ? "text-red-700" : "text-amber-700")}>
            {routeDescription}
          </p>
        </div>

        {/* Comment form */}
        <form onSubmit={handleSubmit(handleValid)} noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="reject-comment" className="text-sm font-medium text-on-surface">
              Lý do{" "}
              {effectiveOnReject.reason_required && (
                <span className="text-red-500 ml-0.5">*</span>
              )}
            </Label>
            <textarea
              {...rest}
              id="reject-comment"
              ref={(el) => {
                formRef(el);
                firstInputRef.current = el;
              }}
              className={cn(
                "w-full rounded-lg px-3 py-2 text-sm font-body resize-none",
                "bg-surface-container text-on-surface placeholder:text-on-surface-variant",
                "border-0 outline-none ring-1 ring-transparent",
                "focus:ring-primary/40 transition-shadow",
                errors.comment && "ring-red-400"
              )}
              rows={4}
              placeholder={
                effectiveOnReject.reason_required
                  ? "Nhập lý do rõ ràng (tối thiểu 10 ký tự)..."
                  : "Ghi chú thêm (tuỳ chọn)..."
              }
              onKeyDown={(e) => {
                // Prevent Enter from submitting — user must click button
                if (e.key === "Enter" && !e.shiftKey) {
                  e.stopPropagation();
                }
              }}
            />
            {errors.comment && (
              <p className="text-xs text-red-600 font-body">{errors.comment.message}</p>
            )}
          </div>

          <div className="flex gap-3 justify-end mt-5">
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              disabled={isPending}
            >
              Hủy
            </Button>
            <Button
              type="submit"
              variant={isRejectAction ? "destructive" : "default"}
              disabled={isPending}
            >
              {isPending
                ? "Đang gửi..."
                : isRejectAction
                  ? "Xác nhận Từ chối"
                  : "Gửi yêu cầu"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
