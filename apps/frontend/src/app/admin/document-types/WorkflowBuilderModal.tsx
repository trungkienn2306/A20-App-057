"use client";

/**
 * SCR-ADM-03 — N-Step Workflow Builder Modal.
 * Visual drag-friendly list of workflow steps.
 * Each step: dept_id (select), role_required, ai_auto_route_capable (future).
 * Rewritten to Dev 1 design system: shadcn components, Tailwind color classes.
 */

import { useQuery, useMutation } from "@tanstack/react-query";
import { useForm, useFieldArray, type SubmitErrorHandler } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useEffect, useState } from "react";
import toast from "react-hot-toast";
import { X, Plus, Trash2, GripVertical, Bot } from "lucide-react";

import { fetchDepartments } from "@/services/departments";
import { updateWorkflow } from "@/services/documentTypes";
import type { DocumentTypeRead, WorkflowStep, OnRejectConfig } from "@/types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { OnRejectPanel } from "./OnRejectPanel";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

// ── Zod schema ────────────────────────────────────────────────────────────────

const onRejectSchema = z.object({
  action: z.enum(["TERMINAL_REJECT", "RETURN_TO_STUDENT", "ROUTE_TO_STEP", "ROUTE_TO_DEPT"] as const),
  reason_required: z.boolean(),
  target_step_index: z.number().optional(),
  target_dept_id: z.string().uuid("Phòng ban đích không hợp lệ").optional(),
});

const stepSchema = z.object({
  dept_id: z.string().uuid("Phải chọn phòng ban hợp lệ"),
  role_required: z.enum(["STAFF", "APPROVER"] as const),
  ai_auto_route_capable: z.boolean(),
  on_reject: onRejectSchema,
});

const workflowSchema = z.object({
  steps: z
    .array(stepSchema)
    .min(1, "Quy trình phải có ít nhất 1 bước"),
}).superRefine((value, ctx) => {
  value.steps.forEach((step, index) => {
    const action = step.on_reject?.action ?? "TERMINAL_REJECT";
    if (action === "ROUTE_TO_STEP") {
      if (typeof step.on_reject?.target_step_index !== "number") {
        ctx.addIssue({
          code: "custom",
          path: ["steps", index, "on_reject", "target_step_index"],
          message: "Vui lòng chọn bước đích khi cấu hình quay về bước.",
        });
        return;
      }
      const target = step.on_reject.target_step_index;
      if (target < 0 || target >= value.steps.length) {
        ctx.addIssue({
          code: "custom",
          path: ["steps", index, "on_reject", "target_step_index"],
          message: "Bước đích nằm ngoài phạm vi quy trình.",
        });
      }
      if (target === index) {
        ctx.addIssue({
          code: "custom",
          path: ["steps", index, "on_reject", "target_step_index"],
          message: "Không thể quay về chính bước hiện tại.",
        });
      }
    }

    if (action === "ROUTE_TO_DEPT" && !step.on_reject?.target_dept_id) {
      ctx.addIssue({
        code: "custom",
        path: ["steps", index, "on_reject", "target_dept_id"],
        message: "Vui lòng chọn phòng ban đích khi chuyển phòng ban.",
      });
    }
  });
});

type FormValues = z.infer<typeof workflowSchema>;

interface Props {
  docType: DocumentTypeRead;
  onSaved: (updatedDocType: DocumentTypeRead) => void | Promise<void>;
  onClose: () => void;
}

export function WorkflowBuilderModal({ docType, onSaved, onClose }: Props) {
  const { data: departments = [], isLoading: isLoadingDepartments } = useQuery({
    queryKey: ["departments"],
    queryFn: () => fetchDepartments(),
  });

  function normalizeOnRejectForForm(
    raw: OnRejectConfig | undefined,
    stepIndex: number,
    totalSteps: number,
  ): OnRejectConfig {
    const base: OnRejectConfig = {
      action: raw?.action ?? "TERMINAL_REJECT",
      reason_required: raw?.reason_required ?? true,
      target_step_index: raw?.target_step_index,
      target_dept_id: raw?.target_dept_id,
    };

    if (base.action === "ROUTE_TO_STEP") {
      if (totalSteps < 2) {
        return { action: "TERMINAL_REJECT", reason_required: base.reason_required };
      }
      const fallbackStep = stepIndex === 0 ? 1 : 0;
      const target =
        typeof base.target_step_index === "number" ? base.target_step_index : fallbackStep;
      if (target < 0 || target >= totalSteps || target === stepIndex) {
        return {
          action: "ROUTE_TO_STEP",
          reason_required: base.reason_required,
          target_step_index: fallbackStep,
        };
      }
      return {
        action: "ROUTE_TO_STEP",
        reason_required: base.reason_required,
        target_step_index: target,
      };
    }

    if (base.action === "ROUTE_TO_DEPT") {
      return {
        action: "ROUTE_TO_DEPT",
        reason_required: base.reason_required,
        target_dept_id: base.target_dept_id,
      };
    }

    return {
      action: base.action,
      reason_required: base.reason_required,
    };
  }

  const defaultSteps = docType.workflow_steps.map((s, index, arr) => ({
    dept_id: s.dept_id,
    role_required: ((s as { role_required?: string }).role_required ??
      (s as { role?: string }).role ??
      "STAFF") as "STAFF" | "APPROVER",
    ai_auto_route_capable: (s as { ai_auto_route_capable?: boolean }).ai_auto_route_capable ??
      (s as { auto_approve_if_ai_confident?: boolean }).auto_approve_if_ai_confident ??
      false,
    on_reject: normalizeOnRejectForForm(
      s.on_reject,
      index,
      arr.length,
    ),
  }));

  const [validationSummary, setValidationSummary] = useState<string[]>([]);

  const {
    control,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(workflowSchema),
    defaultValues: { steps: defaultSteps.length > 0 ? defaultSteps : [] },
  });

  const { fields, append, remove } = useFieldArray({ control, name: "steps" });

  const steps = watch("steps");
  const stepCount = steps.length;
  useEffect(() => {
    if (!errors.steps && validationSummary.length > 0) {
      setValidationSummary([]);
    }
  }, [errors.steps, validationSummary.length]);

  const saveMut = useMutation({
    mutationFn: (stepsArg: WorkflowStep[]) => updateWorkflow(docType.id, stepsArg),
    onSuccess: async (updatedDocType) => {
      try {
        await onSaved(updatedDocType);
      } catch {
        // Cache refresh is best-effort; workflow save already succeeded server-side.
      }
      toast.success("Cập nhật quy trình thành công");
      onClose();
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        const firstDetail = Array.isArray(err.detail) ? err.detail[0] : undefined;
        const detailMessage =
          firstDetail && typeof firstDetail.msg === "string"
            ? ` (${firstDetail.msg})`
            : "";
        toast.error(`${err.message}${detailMessage}`);
      } else {
        toast.error("Có lỗi xảy ra");
      }
      console.error("[WorkflowBuilderModal] workflow save failed", err);
    },
  });

  function handleValid(values: FormValues) {
    setValidationSummary([]);
    console.debug("[WorkflowBuilderModal] submit valid, sending workflow update", {
      docTypeId: docType.id,
      stepCount: values.steps.length,
    });
    const stepsArg: WorkflowStep[] = values.steps.map((s, i) => ({
      step_index: i,
      dept_id: s.dept_id,
      role: s.role_required,
      auto_approve_if_ai_confident: s.ai_auto_route_capable,
      on_reject: s.on_reject as OnRejectConfig,
    }));
    saveMut.mutate(stepsArg);
  }

  function buildValidationSummary(formErrors: Parameters<SubmitErrorHandler<FormValues>>[0]) {
    const entries: string[] = [];

    if (typeof formErrors.steps?.message === "string") {
      entries.push(formErrors.steps.message);
    }

    const stepErrors = Array.isArray(formErrors.steps) ? formErrors.steps : [];
    stepErrors.forEach((stepError, index) => {
      if (!stepError) return;
      if (stepError.dept_id?.message) {
        entries.push(`Bước ${index + 1}: ${stepError.dept_id.message}`);
      }
      if (stepError.on_reject?.target_step_index?.message) {
        entries.push(`Bước ${index + 1}: ${stepError.on_reject.target_step_index.message}`);
      }
      if (stepError.on_reject?.target_dept_id?.message) {
        entries.push(`Bước ${index + 1}: ${stepError.on_reject.target_dept_id.message}`);
      }
    });

    return entries;
  }

  const handleInvalid: SubmitErrorHandler<FormValues> = (formErrors) => {
    const summary = buildValidationSummary(formErrors);
    setValidationSummary(summary);
    console.debug("[WorkflowBuilderModal] submit blocked by validation", {
      summary,
      raw: formErrors,
    });
    toast.error(summary[0] ?? "Quy trình chưa hợp lệ. Vui lòng kiểm tra lại các bước xử lý.");
  };

  function addStep() {
    if (isLoadingDepartments) {
      toast.error("Danh sách phòng ban đang tải, vui lòng thử lại sau vài giây.");
      return;
    }
    if (departments.length === 0) {
      toast.error("Chưa có phòng ban để cấu hình quy trình.");
      return;
    }
    append({
      dept_id: departments[0]?.id ?? "",
      role_required: "STAFF",
      ai_auto_route_capable: false,
      on_reject: { action: "TERMINAL_REJECT", reason_required: true },
    });
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-on-surface/20 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
    >
      <div className="bg-surface-container-lowest rounded-2xl shadow-ambient-lg w-full max-w-2xl flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-surface-container-high">
          <div>
            <h2 className="font-headline text-xl font-bold text-on-surface">
              Quy trình phê duyệt
            </h2>
            <p className="text-sm font-body text-on-surface-variant mt-0.5">
              {docType.name}
            </p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="h-8 w-8 p-0 rounded-lg"
            onClick={onClose}
            aria-label="Đóng"
          >
            <X size={18} />
          </Button>
        </div>

        {/* Steps list */}
        <div className="flex-1 overflow-y-auto px-6 py-4">
          {validationSummary.length > 0 && (
            <div className="mb-3 rounded-lg border border-error/30 bg-error/5 px-3 py-2">
              <p className="text-xs font-semibold text-error mb-1">Cần kiểm tra lại các bước:</p>
              <ul className="list-disc pl-4 space-y-0.5">
                {validationSummary.map((item) => (
                  <li key={item} className="text-xs text-error font-body">
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <form id="workflow-form" onSubmit={handleSubmit(handleValid, handleInvalid)} noValidate>
            <div className="space-y-3">
              {fields.map((field, index) => (
                <div
                  key={field.id}
                  className="flex items-start gap-3 p-4 rounded-xl bg-surface-container-low"
                >
                  {/* Step number + drag handle */}
                  <div className="flex items-center gap-2 mt-1.5 flex-shrink-0">
                    <GripVertical
                      size={16}
                      className="text-on-surface-variant cursor-grab"
                    />
                    <div className="w-6 h-6 rounded-full bg-primary/10 flex items-center justify-center text-xs font-bold text-primary flex-shrink-0">
                      {index + 1}
                    </div>
                  </div>

                  {/* Fields */}
                  <div className="flex-1 grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {/* Phòng ban xử lý */}
                    <div className="space-y-1.5">
                      <Label htmlFor={`step-dept-${index}`} className="text-xs">
                        Phòng ban xử lý <span className="text-error">*</span>
                      </Label>
                      <Select
                        value={steps[index]?.dept_id ?? ""}
                        onValueChange={(val) =>
                          setValue(`steps.${index}.dept_id`, val, {
                            shouldDirty: true,
                            shouldTouch: true,
                            shouldValidate: true,
                          })
                        }
                      >
                        <SelectTrigger
                          id={`step-dept-${index}`}
                          className={cn(
                            "h-9 text-xs",
                            errors.steps?.[index]?.dept_id
                              ? "border-b-error"
                              : ""
                          )}
                        >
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
                      {errors.steps?.[index]?.dept_id && (
                        <p className="text-xs text-error font-body">
                          {errors.steps[index]?.dept_id?.message}
                        </p>
                      )}
                    </div>

                    {/* Vai trò yêu cầu */}
                    <div className="space-y-1.5">
                      <Label htmlFor={`step-role-${index}`} className="text-xs">
                        Vai trò yêu cầu
                      </Label>
                      <Select
                        value={steps[index]?.role_required ?? "STAFF"}
                        onValueChange={(val) =>
                          setValue(
                            `steps.${index}.role_required`,
                            val as "STAFF" | "APPROVER",
                            {
                              shouldDirty: true,
                              shouldTouch: true,
                              shouldValidate: true,
                            }
                          )
                        }
                      >
                        <SelectTrigger id={`step-role-${index}`} className="h-9 text-xs">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="STAFF" className="text-xs">
                            Nhân viên
                          </SelectItem>
                          <SelectItem value="APPROVER" className="text-xs">
                            Người duyệt
                          </SelectItem>
                        </SelectContent>
                      </Select>
                    </div>

                    {/* AI auto-route flag — stored now, not acted upon until Phase 2 */}
                    <label
                      className="flex items-center gap-2 col-span-full cursor-pointer"
                      title="Tính năng sẽ kích hoạt trong Phase 2"
                    >
                      <input
                        type="checkbox"
                        checked={steps[index]?.ai_auto_route_capable ?? false}
                        onChange={(e) =>
                          setValue(
                            `steps.${index}.ai_auto_route_capable`,
                            e.target.checked,
                            { shouldDirty: true }
                          )
                        }
                        className="w-4 h-4 rounded accent-primary"
                      />
                      <span className="text-xs font-body text-on-surface-variant flex items-center gap-1">
                        <Bot size={13} />
                        AI có thể tự động định tuyến bước này (Phase 2)
                      </span>
                    </label>

                    {/* On-reject routing config — Ground Truth §5.2 */}
                    <OnRejectPanel
                      stepIndex={index}
                      totalSteps={stepCount}
                      value={
                        steps[index]?.on_reject ?? {
                          action: "TERMINAL_REJECT",
                          reason_required: true,
                        }
                      }
                      departments={departments}
                      onChange={(config) =>
                        setValue(`steps.${index}.on_reject`, config, {
                          shouldDirty: true,
                          shouldTouch: true,
                          shouldValidate: true,
                        })
                      }
                      error={
                        errors.steps?.[index]?.on_reject
                          ? {
                              target_step_index:
                                errors.steps[index]?.on_reject?.target_step_index?.message,
                              target_dept_id:
                                errors.steps[index]?.on_reject?.target_dept_id?.message,
                            }
                          : undefined
                      }
                    />
                  </div>

                  {/* Remove */}
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="h-8 w-8 p-0 rounded-lg mt-1 flex-shrink-0 text-error hover:text-error"
                    onClick={() => remove(index)}
                    aria-label={`Xóa bước ${index + 1}`}
                    disabled={fields.length === 1}
                  >
                    <Trash2 size={15} />
                  </Button>
                </div>
              ))}
            </div>

            <Button
              type="button"
              variant="outline"
              className="w-full mt-4 gap-2"
              onClick={addStep}
              disabled={saveMut.isPending || isLoadingDepartments || departments.length === 0}
            >
              <Plus size={16} />
              Thêm bước
            </Button>
          </form>
        </div>

        {/* Footer */}
        <div className="flex gap-3 justify-end px-6 py-4 border-t border-surface-container-high">
          <Button
            variant="outline"
            onClick={onClose}
            disabled={saveMut.isPending}
          >
            Hủy
          </Button>
          <Button
            type="submit"
            form="workflow-form"
            disabled={saveMut.isPending}
          >
            {saveMut.isPending ? "Đang lưu..." : "Lưu quy trình"}
          </Button>
        </div>
      </div>
    </div>
  );
}
