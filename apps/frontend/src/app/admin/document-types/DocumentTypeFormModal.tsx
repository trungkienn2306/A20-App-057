"use client";

import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { X } from "lucide-react";
import type { DocumentTypeRead, DocumentTypeCreate } from "@/types";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const docTypeSchema = z.object({
  name: z
    .string()
    .min(1, "Tên loại hồ sơ không được để trống")
    .max(100, "Tối đa 100 ký tự"),
  sla_hours: z
    .number({ invalid_type_error: "Phải là số nguyên" })
    .int("Phải là số nguyên")
    .min(1, "Thời gian xử lý ít nhất 1 giờ")
    .max(720, "Thời gian xử lý tối đa 720 giờ (30 ngày)"),
});

type FormValues = z.infer<typeof docTypeSchema>;

interface Props {
  initial: DocumentTypeRead | null;
  isPending: boolean;
  onSubmit: (data: DocumentTypeCreate) => void;
  onClose: () => void;
}

export function DocumentTypeFormModal({ initial, isPending, onSubmit, onClose }: Props) {
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(docTypeSchema),
    defaultValues: {
      name: initial?.name ?? "",
      sla_hours: initial?.sla_hours ?? 48,
    },
  });

  useEffect(() => {
    reset({
      name: initial?.name ?? "",
      sla_hours: initial?.sla_hours ?? 48,
    });
  }, [initial, reset]);

  function handleValid(values: FormValues) {
    onSubmit({
      ...values,
      // Preserve existing workflow_steps on plain edit; workflow is managed separately
      workflow_steps: initial?.workflow_steps ?? [],
    });
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-on-surface/20 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
    >
      <div className="bg-surface-container-lowest rounded-2xl shadow-ambient-lg p-8 w-full max-w-md">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <h2 className="font-headline text-xl font-bold text-on-surface">
            {initial ? "Sửa loại hồ sơ" : "Thêm loại hồ sơ mới"}
          </h2>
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

        <form onSubmit={handleSubmit(handleValid)} noValidate>
          <div className="space-y-5">
            {/* Tên loại hồ sơ */}
            <div className="space-y-1.5">
              <Label htmlFor="doctype-name">
                Tên loại hồ sơ <span className="text-error">*</span>
              </Label>
              <Input
                id="doctype-name"
                {...register("name")}
                placeholder="VD: Xin xác nhận sinh viên"
                autoFocus
                className={errors.name ? "border-b-error focus:border-b-error" : ""}
              />
              {errors.name && (
                <p className="text-xs text-error font-body">{errors.name.message}</p>
              )}
            </div>

            {/* Thời gian xử lý (giờ) */}
            <div className="space-y-1.5">
              <Label htmlFor="doctype-sla">
                Thời gian xử lý (giờ) <span className="text-error">*</span>
              </Label>
              <Input
                id="doctype-sla"
                {...register("sla_hours", { valueAsNumber: true })}
                type="number"
                min={1}
                max={720}
                className={errors.sla_hours ? "border-b-error focus:border-b-error" : ""}
              />
              <p className="text-xs text-on-surface-variant font-body">
                Thời hạn xử lý mặc định tính theo giờ (VD: 48 = 2 ngày)
              </p>
              {errors.sla_hours && (
                <p className="text-xs text-error font-body">{errors.sla_hours.message}</p>
              )}
            </div>
          </div>

          {/* Actions */}
          <div className="flex gap-3 justify-end mt-8">
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              disabled={isPending}
            >
              Hủy
            </Button>
            <Button type="submit" disabled={isPending}>
              {isPending ? "Đang lưu..." : initial ? "Lưu thay đổi" : "Tạo mới"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
