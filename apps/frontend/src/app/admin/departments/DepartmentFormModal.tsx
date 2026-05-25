"use client";

import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { X } from "lucide-react";
import type { DepartmentRead, DepartmentCreate, DepartmentType } from "@/types";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

// ── Validation schema (mirrors backend DepartmentCreate) ──────────────────────

const departmentSchema = z.object({
  name: z
    .string()
    .min(1, "Tên phòng ban không được để trống")
    .max(100, "Tên tối đa 100 ký tự"),
  code: z
    .string()
    .min(1, "Mã không được để trống")
    .max(20, "Mã tối đa 20 ký tự")
    .regex(/^[A-Z0-9_]+$/, "Chỉ dùng chữ in hoa, số và dấu _"),
  type: z.enum(["OFFICE", "FACULTY"] as const),
});

type FormValues = z.infer<typeof departmentSchema>;

interface Props {
  initial: DepartmentRead | null;
  isPending: boolean;
  onSubmit: (data: DepartmentCreate) => void;
  onClose: () => void;
}

const DEPT_TYPE_OPTIONS: { value: DepartmentType; label: string }[] = [
  { value: "OFFICE", label: "Phòng ban (Office)" },
  { value: "FACULTY", label: "Khoa / Bộ môn (Faculty)" },
];

export function DepartmentFormModal({ initial, isPending, onSubmit, onClose }: Props) {
  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(departmentSchema),
    defaultValues: {
      name: initial?.name ?? "",
      code: initial?.code ?? "",
      type: initial?.type ?? "OFFICE",
    },
  });

  // Sync when switching between create / edit
  useEffect(() => {
    reset({
      name: initial?.name ?? "",
      code: initial?.code ?? "",
      type: initial?.type ?? "OFFICE",
    });
  }, [initial, reset]);

  const selectedType = watch("type");

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-on-surface/20 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={initial ? "Sửa phòng ban" : "Thêm phòng ban"}
    >
      <div className="bg-surface-container-lowest rounded-2xl shadow-ambient-lg p-8 w-full max-w-md">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <h2 className="font-headline text-xl font-bold text-on-surface">
            {initial ? "Sửa phòng ban" : "Thêm phòng ban mới"}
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

        {/* Form */}
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <div className="space-y-5">
            {/* Tên phòng ban */}
            <div className="space-y-1.5">
              <Label htmlFor="dept-name">
                Tên phòng ban <span className="text-error">*</span>
              </Label>
              <Input
                id="dept-name"
                {...register("name")}
                placeholder="VD: Phòng Công tác Sinh viên"
                autoFocus
                className={errors.name ? "border-b-error focus:border-b-error" : ""}
              />
              {errors.name && (
                <p className="text-xs text-error font-body">{errors.name.message}</p>
              )}
            </div>

            {/* Mã code */}
            <div className="space-y-1.5">
              <Label htmlFor="dept-code">
                Mã code <span className="text-error">*</span>
              </Label>
              <Input
                id="dept-code"
                {...register("code")}
                placeholder="VD: PHONG_CTSV"
                className={cn(
                  "font-mono",
                  errors.code ? "border-b-error focus:border-b-error" : ""
                )}
              />
              <p className="text-xs text-on-surface-variant font-body">
                Chỉ dùng chữ in hoa, số và dấu _
              </p>
              {errors.code && (
                <p className="text-xs text-error font-body">{errors.code.message}</p>
              )}
            </div>

            {/* Loại phòng ban */}
            <div className="space-y-1.5">
              <Label htmlFor="dept-type">
                Loại phòng ban <span className="text-error">*</span>
              </Label>
              <Select
                value={selectedType}
                onValueChange={(val) => setValue("type", val as DepartmentType)}
              >
                <SelectTrigger id="dept-type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {DEPT_TYPE_OPTIONS.map((opt) => (
                    <SelectItem key={opt.value} value={opt.value}>
                      {opt.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {errors.type && (
                <p className="text-xs text-error font-body">{errors.type.message}</p>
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

// Local cn helper (avoids extra import file ambiguity in modal)
function cn(...classes: (string | undefined | false)[]): string {
  return classes.filter(Boolean).join(" ");
}
