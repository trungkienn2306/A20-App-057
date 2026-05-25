"use client";

/**
 * UserFormModal — Create / Edit user accounts.
 *
 * Ground Truth §3.3: dept_id bắt buộc khi role là STAFF hoặc APPROVER.
 * Dùng Zod superRefine để validate conditional dept_id requirement.
 * Pattern: react-hook-form + zodResolver + shadcn components.
 */

import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";

import type { UserRole, UUID } from "@/types";
import type { UserRead, UserCreate, UserUpdate } from "@/services/users";
import { fetchDepartments } from "@/services/departments";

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
import { cn } from "@/lib/cn";

// ── Roles that require dept assignment ────────────────────────────────────────

const NEEDS_DEPT: UserRole[] = ["STAFF", "APPROVER"];

const ROLE_OPTIONS: { value: UserRole; label: string }[] = [
  { value: "STUDENT", label: "Sinh viên" },
  { value: "STAFF", label: "Nhân viên" },
  { value: "APPROVER", label: "Người duyệt" },
  { value: "ADMIN", label: "Quản trị viên" },
];

// ── Zod schema with conditional dept_id ──────────────────────────────────────

const userSchema = z
  .object({
    full_name: z
      .string()
      .min(2, "Họ tên phải có ít nhất 2 ký tự")
      .max(255, "Tối đa 255 ký tự"),
    email: z.string().email("Email không hợp lệ").max(255),
    password: z.string().min(8, "Mật khẩu ít nhất 8 ký tự").max(128).optional().or(z.literal("")),
    role: z.enum(["STUDENT", "STAFF", "APPROVER", "ADMIN"] as const),
    dept_id: z.string().uuid("UUID không hợp lệ").optional().or(z.literal("")).or(z.literal(undefined)),
    student_id: z.string().max(50).optional().or(z.literal("")),
  })
  .superRefine((data, ctx) => {
    // dept_id bắt buộc với STAFF / APPROVER — Ground Truth §3.3
    if (NEEDS_DEPT.includes(data.role) && !data.dept_id) {
      ctx.addIssue({
        path: ["dept_id"],
        code: z.ZodIssueCode.custom,
        message: "Nhân viên/Approver bắt buộc phải được gán phòng ban",
      });
    }
    // password bắt buộc khi tạo mới (initial === null handled by parent)
  });

type FormValues = z.infer<typeof userSchema>;

// ── Props ─────────────────────────────────────────────────────────────────────

interface Props {
  /** null = create mode; UserRead = edit mode */
  initial: UserRead | null;
  isPending: boolean;
  onSubmit: (data: UserCreate | UserUpdate) => void;
  onClose: () => void;
}

// ── Component ─────────────────────────────────────────────────────────────────

export function UserFormModal({ initial, isPending, onSubmit, onClose }: Props) {
  const isEdit = initial !== null;

  const { data: departments = [] } = useQuery({
    queryKey: ["departments"],
    queryFn: () => fetchDepartments(),
  });

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    setError,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(userSchema),
    defaultValues: {
      full_name: initial?.full_name ?? "",
      email: initial?.email ?? "",
      password: "",
      role: initial?.role ?? "STUDENT",
      dept_id: initial?.dept_id ?? "",
      student_id: initial?.student_id ?? "",
    },
  });

  // Sync form when switching create/edit
  useEffect(() => {
    reset({
      full_name: initial?.full_name ?? "",
      email: initial?.email ?? "",
      password: "",
      role: initial?.role ?? "STUDENT",
      dept_id: initial?.dept_id ?? "",
      student_id: initial?.student_id ?? "",
    });
  }, [initial, reset]);

  const watchedRole = watch("role");
  const needsDept = NEEDS_DEPT.includes(watchedRole);
  const isStudent = watchedRole === "STUDENT";

  useEffect(() => {
    if (!isStudent) {
      setValue("student_id", "", { shouldDirty: true });
    }
    if (!needsDept) {
      setValue("dept_id", "", { shouldDirty: true, shouldValidate: true });
    }
  }, [isStudent, needsDept, setValue]);

  function handleValid(values: FormValues) {
    if (!isEdit && !values.password) {
      setError("password", {
        type: "custom",
        message: "Mật khẩu là bắt buộc khi tạo mới tài khoản.",
      });
      return;
    }

    const deptId = needsDept ? (values.dept_id as UUID) : null;
    const studentId = isStudent ? (values.student_id ?? null) : null;

    if (isEdit) {
      const payload: UserUpdate = {
        full_name: values.full_name,
        role: values.role,
        dept_id: deptId,
        student_id: studentId,
      };
      onSubmit(payload);
      return;
    }

    const payload: UserCreate = {
      full_name: values.full_name,
      email: values.email,
      password: values.password || "",
      role: values.role,
      dept_id: deptId,
      student_id: studentId,
    };
    onSubmit(payload);
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-on-surface/20 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={isEdit ? "Sửa tài khoản" : "Thêm tài khoản mới"}
    >
      <div className="bg-surface-container-lowest rounded-2xl shadow-ambient-lg p-8 w-full max-w-lg max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <h2 className="font-headline text-xl font-bold text-on-surface">
            {isEdit ? "Sửa tài khoản" : "Thêm tài khoản mới"}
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
            {/* Họ tên */}
            <div className="space-y-1.5">
              <Label htmlFor="user-name">
                Họ và tên <span className="text-error">*</span>
              </Label>
              <Input
                id="user-name"
                {...register("full_name")}
                placeholder="VD: Nguyễn Văn A"
                autoFocus
                className={errors.full_name ? "border-b-error" : ""}
              />
              {errors.full_name && (
                <p className="text-xs text-error font-body">{errors.full_name.message}</p>
              )}
            </div>

            {/* Email */}
            <div className="space-y-1.5">
              <Label htmlFor="user-email">
                Email <span className="text-error">*</span>
              </Label>
              <Input
                id="user-email"
                type="email"
                {...register("email")}
                placeholder="example@university.edu.vn"
                disabled={isEdit} // email không được đổi khi edit
                className={cn(
                  errors.email ? "border-b-error" : "",
                  isEdit ? "opacity-60 cursor-not-allowed" : ""
                )}
              />
              {errors.email && (
                <p className="text-xs text-error font-body">{errors.email.message}</p>
              )}
            </div>

            {/* Password — chỉ bắt buộc khi tạo mới */}
            <div className="space-y-1.5">
              <Label htmlFor="user-password">
                Mật khẩu {!isEdit && <span className="text-error">*</span>}
                {isEdit && (
                  <span className="text-xs text-on-surface-variant ml-1">(để trống = giữ nguyên)</span>
                )}
              </Label>
              <Input
                id="user-password"
                type="password"
                {...register("password")}
                placeholder={isEdit ? "Để trống nếu không đổi mật khẩu" : "Ít nhất 8 ký tự"}
                disabled={isEdit}
                className={errors.password ? "border-b-error" : ""}
              />
              {errors.password && (
                <p className="text-xs text-error font-body">{errors.password.message}</p>
              )}
            </div>

            {/* Role */}
            <div className="space-y-1.5">
              <Label htmlFor="user-role">
                Vai trò <span className="text-error">*</span>
              </Label>
              <Select
                value={watchedRole}
                onValueChange={(val) => {
                  setValue("role", val as UserRole, { shouldDirty: true, shouldValidate: true });
                  // Reset dept_id when switching away from STAFF/APPROVER
                  if (!NEEDS_DEPT.includes(val as UserRole)) {
                    setValue("dept_id", "", { shouldDirty: true, shouldValidate: true });
                  }
                }}
              >
                <SelectTrigger id="user-role">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {ROLE_OPTIONS.map((opt) => (
                    <SelectItem key={opt.value} value={opt.value}>
                      {opt.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {errors.role && (
                <p className="text-xs text-error font-body">{errors.role.message}</p>
              )}
            </div>

            {/* Phòng ban — chỉ hiển thị khi role cần dept — Ground Truth §3.3 */}
            {needsDept && (
              <div className="space-y-1.5">
                <Label htmlFor="user-dept">
                  Phòng ban <span className="text-error">*</span>
                </Label>
                <Select
                  value={watch("dept_id") ?? ""}
                  onValueChange={(val) =>
                    setValue("dept_id", val, {
                      shouldDirty: true,
                      shouldValidate: true,
                    })
                  }
                >
                  <SelectTrigger
                    id="user-dept"
                    className={errors.dept_id ? "border-b-error" : ""}
                  >
                    <SelectValue placeholder="-- Chọn phòng ban --" />
                  </SelectTrigger>
                  <SelectContent>
                    {departments.map((d) => (
                      <SelectItem key={d.id} value={d.id}>
                        {d.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                {errors.dept_id && (
                  <p className="text-xs text-error font-body">{errors.dept_id.message}</p>
                )}
              </div>
            )}

            {(watchedRole === "STAFF" || watchedRole === "APPROVER") && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                Cập nhật phòng ban sẽ ảnh hưởng quyền duyệt sau lần đăng nhập hoặc refresh token tiếp theo.
              </div>
            )}

            {/* Student ID — chỉ hiện với STUDENT role */}
            {isStudent && (
              <div className="space-y-1.5">
                <Label htmlFor="user-student-id">Mã sinh viên</Label>
                <Input
                  id="user-student-id"
                  {...register("student_id")}
                  placeholder="VD: 21110000"
                  className={errors.student_id ? "border-b-error" : ""}
                />
                {errors.student_id && (
                  <p className="text-xs text-error font-body">{errors.student_id.message}</p>
                )}
              </div>
            )}
          </div>

          {/* Actions */}
          <div className="flex gap-3 justify-end mt-8">
            <Button type="button" variant="outline" onClick={onClose} disabled={isPending}>
              Hủy
            </Button>
            <Button type="submit" disabled={isPending}>
              {isPending ? "Đang lưu..." : isEdit ? "Lưu thay đổi" : "Tạo tài khoản"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
