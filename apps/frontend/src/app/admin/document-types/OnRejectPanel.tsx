"use client";

/**
 * OnRejectPanel — per-step on_reject routing configuration.
 *
 * Ground Truth §5.2: Mỗi workflow step PHẢI có on_reject config.
 * Admin có thể chọn 1 trong 4 hành động:
 *   - TERMINAL_REJECT: Hủy vĩnh viễn
 *   - RETURN_TO_STUDENT: Trả về sinh viên (→ NEEDS_UPDATE)
 *   - ROUTE_TO_STEP: Quay về bước N
 *   - ROUTE_TO_DEPT: Chuyển đến phòng ban đặc biệt
 *
 * Sử dụng accordion pattern: collapsed by default để không chiếm quá nhiều space.
 */

import { useState } from "react";
import { ChevronDown, ChevronUp, AlertTriangle } from "lucide-react";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/cn";
import type { OnRejectAction, OnRejectConfig, DepartmentRead } from "@/types";

// ── Action options ─────────────────────────────────────────────────────────────

const ACTION_OPTIONS: { value: OnRejectAction; label: string; description: string }[] = [
  {
    value: "TERMINAL_REJECT",
    label: "🔴 Hủy vĩnh viễn",
    description: "Hồ sơ bị từ chối hoàn toàn, không thể khôi phục",
  },
  {
    value: "RETURN_TO_STUDENT",
    label: "📤 Trả về sinh viên",
    description: "Sinh viên nhận thông báo NEEDS_UPDATE để bổ sung tài liệu",
  },
  {
    value: "ROUTE_TO_STEP",
    label: "🔄 Quay về bước trước",
    description: "Hồ sơ được định tuyến lại về một bước cụ thể trong quy trình",
  },
  {
    value: "ROUTE_TO_DEPT",
    label: "🏢 Chuyển phòng ban đặc biệt",
    description: "Chuyển đến phòng ban xử lý ngoại lệ",
  },
];

// ── Props ──────────────────────────────────────────────────────────────────────

interface Props {
  stepIndex: number;
  totalSteps: number;
  value: OnRejectConfig;
  departments: DepartmentRead[];
  onChange: (config: OnRejectConfig) => void;
  error?: {
    target_step_index?: string;
    target_dept_id?: string;
  };
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function getActionBadgeColor(action: OnRejectAction): string {
  switch (action) {
    case "TERMINAL_REJECT":
      return "bg-red-100 text-red-700";
    case "RETURN_TO_STUDENT":
      return "bg-amber-100 text-amber-700";
    case "ROUTE_TO_STEP":
      return "bg-blue-100 text-blue-700";
    case "ROUTE_TO_DEPT":
      return "bg-purple-100 text-purple-700";
  }
}

function getActionShortLabel(action: OnRejectAction): string {
  switch (action) {
    case "TERMINAL_REJECT": return "Hủy vĩnh viễn";
    case "RETURN_TO_STUDENT": return "Trả về sinh viên";
    case "ROUTE_TO_STEP": return "Quay về bước";
    case "ROUTE_TO_DEPT": return "Chuyển phòng ban";
  }
}

// ── Component ─────────────────────────────────────────────────────────────────

export function OnRejectPanel({
  stepIndex,
  totalSteps,
  value,
  departments,
  onChange,
  error,
}: Props) {
  const [isOpen, setIsOpen] = useState(false);

  const effectiveAction = value.action ?? "TERMINAL_REJECT";
  const routeableSteps = Array.from({ length: totalSteps }, (_, i) => i).filter(
    (i) => i !== stepIndex
  );

  function handleActionChange(action: OnRejectAction) {
    const defaultRouteableStep = routeableSteps[0] ?? 0;
    const updated: OnRejectConfig = {
      action,
      reason_required: value.reason_required ?? true,
      // Reset step-specific fields
      target_step_index:
        action === "ROUTE_TO_STEP"
          ? (value.target_step_index ?? defaultRouteableStep)
          : undefined,
      target_dept_id: action === "ROUTE_TO_DEPT" ? (value.target_dept_id ?? undefined) : undefined,
    };
    onChange(updated);
  }

  function handleReasonRequiredChange(required: boolean) {
    onChange({ ...value, reason_required: required });
  }

  function handleTargetStepChange(stepIdx: number) {
    onChange({ ...value, target_step_index: stepIdx });
  }

  function handleTargetDeptChange(deptId: string) {
    onChange({ ...value, target_dept_id: deptId });
  }

  return (
    <div className="col-span-full border border-surface-container-high rounded-lg overflow-hidden">
      {/* Accordion header */}
      <button
        type="button"
        className={cn(
          "w-full flex items-center justify-between px-3 py-2 text-left transition-colors",
          isOpen
            ? "bg-surface-container-low"
            : "bg-surface-container/50 hover:bg-surface-container-low"
        )}
        onClick={() => setIsOpen((v) => !v)}
        aria-expanded={isOpen}
      >
        <div className="flex items-center gap-2">
          <AlertTriangle
            size={13}
            className={
              effectiveAction === "TERMINAL_REJECT"
                ? "text-red-500"
                : "text-amber-500"
            }
          />
          <span className="text-xs font-body text-on-surface-variant">
            Khi từ chối:
          </span>
          <span
            className={cn(
              "inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold",
              getActionBadgeColor(effectiveAction)
            )}
          >
            {getActionShortLabel(effectiveAction)}
          </span>
        </div>
        {isOpen ? (
          <ChevronUp size={14} className="text-on-surface-variant flex-shrink-0" />
        ) : (
          <ChevronDown size={14} className="text-on-surface-variant flex-shrink-0" />
        )}
      </button>

      {/* Accordion body */}
      {isOpen && (
        <div className="px-3 py-3 space-y-3 border-t border-surface-container-high bg-surface-container-lowest">
          {/* Action select */}
          <div className="space-y-1.5">
            <Label className="text-xs">
              Hành động khi từ chối <span className="text-error">*</span>
            </Label>
            <Select
              value={effectiveAction}
              onValueChange={(val) => handleActionChange(val as OnRejectAction)}
            >
              <SelectTrigger className="h-9 text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {ACTION_OPTIONS.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value} className="text-xs">
                    <div>
                      <div className="font-medium">{opt.label}</div>
                      <div className="text-on-surface-variant text-[11px]">
                        {opt.description}
                      </div>
                    </div>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* ROUTE_TO_STEP: target step selector */}
          {effectiveAction === "ROUTE_TO_STEP" && (
            <div className="space-y-1.5">
              <Label className="text-xs">
                Quay về bước số <span className="text-error">*</span>
              </Label>
              {routeableSteps.length === 0 ? (
                <p className="text-xs text-on-surface-variant font-body">
                  Cần ít nhất 2 bước để sử dụng tính năng này
                </p>
              ) : (
                <Select
                  value={String(value.target_step_index ?? routeableSteps[0])}
                  onValueChange={(val) => handleTargetStepChange(Number(val))}
                >
                  <SelectTrigger className={cn("h-9 text-xs", error?.target_step_index ? "border-b-error" : "")}>
                    <SelectValue placeholder="-- Chọn bước --" />
                  </SelectTrigger>
                  <SelectContent>
                    {routeableSteps.map((i) => (
                      <SelectItem key={i} value={String(i)} className="text-xs">
                        Bước {i + 1}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
              {error?.target_step_index && (
                <p className="text-xs text-error font-body">{error.target_step_index}</p>
              )}
            </div>
          )}

          {/* ROUTE_TO_DEPT: target dept selector */}
          {effectiveAction === "ROUTE_TO_DEPT" && (
            <div className="space-y-1.5">
              <Label className="text-xs">
                Phòng ban nhận hồ sơ <span className="text-error">*</span>
              </Label>
              <Select
                value={value.target_dept_id ?? ""}
                onValueChange={handleTargetDeptChange}
              >
                <SelectTrigger className={cn("h-9 text-xs", error?.target_dept_id ? "border-b-error" : "")}>
                  <SelectValue placeholder="-- Chọn phòng ban --" />
                </SelectTrigger>
                <SelectContent>
                  {departments.map((d) => (
                    <SelectItem key={d.id} value={d.id} className="text-xs">
                      {d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {error?.target_dept_id && (
                <p className="text-xs text-error font-body">{error.target_dept_id}</p>
              )}
            </div>
          )}

          {/* reason_required toggle */}
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={value.reason_required ?? true}
              onChange={(e) => handleReasonRequiredChange(e.target.checked)}
              className="w-4 h-4 rounded accent-primary"
            />
            <span className="text-xs font-body text-on-surface-variant">
              Bắt buộc nhập lý do khi từ chối
            </span>
          </label>
        </div>
      )}
    </div>
  );
}
