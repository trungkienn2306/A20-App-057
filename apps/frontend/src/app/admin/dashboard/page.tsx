"use client";

/**
 * SCR-ADM-00 — Admin Dashboard page.
 * Route: /admin/dashboard  |  Role: ADMIN only
 * Design: "The Digital Chancellor" — bento hero metrics + user management table.
 * Rewritten to Dev 1 design system: shadcn components, Tailwind color classes, no inline style vars.
 */

import { useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { LayoutDashboard, Users, FileStack, Clock, AlertTriangle, CheckCircle2, ArrowRight } from "lucide-react";

import { fetchAdminStats } from "@/services/admin";
import { fetchUsers, updateUser, type UserRead } from "@/services/users";
import type { UserRole } from "@/types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/cn";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

// ── Constants ──────────────────────────────────────────────────────────────────

const ROLE_LABELS: Record<UserRole, string> = {
  ADMIN: "Quản trị viên",
  APPROVER: "Người duyệt",
  STAFF: "Nhân viên",
  STUDENT: "Sinh viên",
};

type RoleBadgeVariant = "error" | "warning" | "default" | "outline";

const ROLE_BADGE_VARIANTS: Record<UserRole, RoleBadgeVariant> = {
  ADMIN: "error",
  APPROVER: "warning",
  STAFF: "default",
  STUDENT: "outline",
};

const ALL_ROLES: UserRole[] = ["ADMIN", "APPROVER", "STAFF", "STUDENT"];

// ── Skeleton loading ───────────────────────────────────────────────────────────

function HeroSkeleton() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
      <Skeleton className="h-24 rounded-xl lg:col-span-2" />
      <Skeleton className="h-24 rounded-xl" />
      <Skeleton className="h-24 rounded-xl" />
    </div>
  );
}

function TableSkeleton() {
  return (
    <div className="space-y-0">
      <Skeleton className="h-11 rounded-none rounded-t-xl" />
      {Array.from({ length: 5 }).map((_, i) => (
        <div key={i} className="flex items-center gap-4 px-4 py-3 bg-surface-container-lowest">
          <Skeleton className="h-4 w-36" />
          <Skeleton className="h-4 flex-1" />
          <Skeleton className="h-5 w-24 rounded-full" />
          <Skeleton className="h-4 w-28" />
          <Skeleton className="h-5 w-16 rounded-full" />
          <Skeleton className="h-8 w-28 rounded-lg" />
        </div>
      ))}
    </div>
  );
}

// ── Stat Card ─────────────────────────────────────────────────────────────────

interface StatCardProps {
  label: string;
  value: number;
  subtitle: string;
  icon: React.ReactNode;
  prominent?: boolean;
  wide?: boolean;
}

function StatCard({ label, value, subtitle, icon, prominent = false, wide = false }: StatCardProps) {
  return (
    <div
      className={cn(
        "rounded-xl p-5 flex flex-col gap-3",
        prominent
          ? "bg-primary-container"
          : "bg-surface-container-lowest shadow-ambient",
        wide ? "lg:col-span-2" : ""
      )}
    >
      <div
        className={cn(
          "flex items-center gap-2",
          prominent ? "text-on-primary/80" : "text-on-surface-variant"
        )}
      >
        {icon}
        <p className="text-xs font-body font-semibold uppercase tracking-widest">
          {label}
        </p>
      </div>
      <div>
        <p
          className={cn(
            "text-4xl font-headline font-bold leading-none",
            prominent ? "text-on-primary" : "text-on-surface"
          )}
        >
          {value}
        </p>
        <p
          className={cn(
            "mt-1 text-xs font-body",
            prominent ? "text-on-primary/75" : "text-on-surface-variant"
          )}
        >
          {subtitle}
        </p>
      </div>
    </div>
  );
}

// ── UserRoleCell ───────────────────────────────────────────────────────────────

interface UserRoleCellProps {
  user: UserRead;
  onSave: (role: UserRole) => void;
  isPending: boolean;
}

function UserRoleCell({ user, onSave, isPending }: UserRoleCellProps) {
  const [selected, setSelected] = useState<UserRole>(user.role);
  const isDirty = selected !== user.role;

  return (
    <div className="flex items-center gap-2">
      <Select
        value={selected}
        onValueChange={(val) => setSelected(val as UserRole)}
        disabled={isPending}
      >
        <SelectTrigger
          className="h-8 min-w-[9rem] text-xs rounded-lg"
          aria-label={`Vai trò của ${user.full_name}`}
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {ALL_ROLES.map((r) => (
            <SelectItem key={r} value={r} className="text-xs">
              {ROLE_LABELS[r]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {isDirty && (
        <Button
          size="sm"
          onClick={() => onSave(selected)}
          disabled={isPending}
        >
          Lưu
        </Button>
      )}
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function AdminDashboardPage() {
  const qc = useQueryClient();

  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ["admin-stats"],
    queryFn: fetchAdminStats,
  });

  const { data: usersPage, isLoading: usersLoading } = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => fetchUsers({ size: 20 }),
  });
  const users = usersPage?.items ?? [];

  const roleUpdateMut = useMutation({
    mutationFn: ({ id, role }: { id: string; role: UserRole }) =>
      updateUser(id, { role }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-users"] });
      toast.success("Đã cập nhật vai trò");
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  function handleRoleSave(userId: string, role: UserRole) {
    roleUpdateMut.mutate({ id: userId, role });
  }

  const isLoading = statsLoading || usersLoading;

  return (
    <div className="space-y-8">
      {/* ── Page header ──────────────────────────────────────────────────── */}
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
          <LayoutDashboard size={20} />
        </div>
        <div>
          <h1 className="font-headline text-2xl font-bold text-on-surface">
            Tổng quan hệ thống
          </h1>
          <p className="text-sm font-body text-on-surface-variant mt-0.5">
            Thống kê và quản lý toàn bộ hồ sơ — thời gian thực
          </p>
        </div>
      </div>

      {/* ── Hero stat cards ───────────────────────────────────────────────── */}
      {isLoading ? (
        <HeroSkeleton />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          <StatCard
            label="Tổng hồ sơ"
            value={stats?.total_documents ?? 0}
            subtitle="Toàn hệ thống"
            icon={<FileStack size={16} />}
            prominent
            wide
          />
          <StatCard
            label="Đang chờ xử lý"
            value={stats?.pending_documents ?? 0}
            subtitle="Cần hành động"
            icon={<Clock size={16} />}
          />
          <StatCard
            label="Quá hạn"
            value={stats?.overdue_documents ?? 0}
            subtitle="Vượt thời gian xử lý"
            icon={<AlertTriangle size={16} />}
          />
          <StatCard
            label="Duyệt hôm nay"
            value={stats?.approved_today ?? 0}
            subtitle="Hoàn thành"
            icon={<CheckCircle2 size={16} />}
          />
        </div>
      )}

      {/* ── User management section ───────────────────────────────────────── */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <Users size={18} className="text-primary" aria-hidden="true" />
          <div>
            <h2 className="text-xl font-headline font-bold text-on-surface">
              Quản lý người dùng (xem nhanh)
            </h2>
            <p className="text-xs font-body text-on-surface-variant">
              Quản trị đầy đủ tại trang Tài khoản.
            </p>
          </div>
        </div>
        <Button asChild variant="outline" size="sm" className="gap-1.5">
          <Link href="/admin/users">
            Đi tới /admin/users
            <ArrowRight size={14} />
          </Link>
        </Button>
      </div>

      <Card className="min-w-0 max-w-full rounded-xl shadow-ambient overflow-hidden p-0">
        {isLoading ? (
          <TableSkeleton />
        ) : (
          <div className="w-full max-w-full overflow-x-auto">
            <table className="w-full min-w-[56rem] text-sm font-body">
            <thead>
              <tr className="bg-surface-container">
                {["Họ tên", "Email", "Vai trò", "Phòng ban", "Trạng thái", "Hành động"].map(
                  (col) => (
                    <th
                      key={col}
                      className="text-left px-4 py-3 text-xs uppercase tracking-widest font-semibold text-on-surface-variant"
                    >
                      {col}
                    </th>
                  )
                )}
              </tr>
            </thead>
            <tbody>
              {users.length === 0 && (
                <tr>
                  <td
                    colSpan={6}
                    className="text-center py-12 text-on-surface-variant"
                  >
                    Không có người dùng nào.
                  </td>
                </tr>
              )}
              {users.map((user, idx) => (
                <tr
                  key={user.id}
                  className={cn(
                    "transition-colors duration-150 hover:bg-surface-container",
                    idx % 2 === 0
                      ? "bg-surface-container-lowest"
                      : "bg-surface-container-low"
                  )}
                >
                  {/* Họ tên */}
                  <td className="px-4 py-3 font-medium text-on-surface">
                    {user.full_name}
                  </td>

                  {/* Email */}
                  <td className="px-4 py-3 text-xs text-on-surface-variant">
                    {user.email}
                  </td>

                  {/* Vai trò badge */}
                  <td className="px-4 py-3">
                    <Badge variant={ROLE_BADGE_VARIANTS[user.role]}>
                      {ROLE_LABELS[user.role]}
                    </Badge>
                  </td>

                  {/* Phòng ban */}
                  <td className="px-4 py-3 text-xs text-on-surface-variant">
                    {user.dept_name ?? "—"}
                  </td>

                  {/* Trạng thái */}
                  <td className="px-4 py-3">
                    <Badge variant={user.status === "ACTIVE" ? "success" : "outline"}>
                      {user.status === "ACTIVE" ? "Hoạt động" : "Vô hiệu"}
                    </Badge>
                  </td>

                  {/* Hành động */}
                  <td className="px-4 py-3">
                    {/* key={user.id + user.role} remounts cell after successful save */}
                    <UserRoleCell
                      key={`${user.id}-${user.role}`}
                      user={user}
                      onSave={(role) => handleRoleSave(user.id, role)}
                      isPending={roleUpdateMut.isPending}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
