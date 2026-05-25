"use client";

/**
 * SCR-ADM-03 — User Management page.
 * Admin-only. CRUD for all user accounts (STUDENT / STAFF / APPROVER / ADMIN).
 *
 * Ground Truth §3.3: dept_id conditional required for STAFF/APPROVER.
 * Ground Truth §2: Standard CRUD pattern — useQuery + useMutation + toast.
 * Stat cards: Tổng, STAFF, APPROVER, STUDENT.
 * Filter chips: All / STAFF / APPROVER / STUDENT / ADMIN.
 */

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Plus, Pencil, Trash2, Users, ShieldCheck, UserCheck, BookOpen } from "lucide-react";
import { format } from "date-fns";
import { vi } from "date-fns/locale";

import {
  fetchUsers,
  createUser,
  updateUser,
  deleteUser,
  type UserRead,
  type UserCreate,
  type UserUpdate,
} from "@/services/users";
import type { UserRole } from "@/types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { UserFormModal } from "./UserFormModal";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { PaginationBar } from "@/components/ui/PaginationBar";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

// ── Constants ──────────────────────────────────────────────────────────────────

const PAGE_SIZE = 15;

const ROLE_LABELS: Record<UserRole, string> = {
  STUDENT: "Sinh viên",
  STAFF: "Nhân viên",
  APPROVER: "Người duyệt",
  ADMIN: "Quản trị viên",
};

const ROLE_BADGE_VARIANT: Record<UserRole, string> = {
  STUDENT: "bg-blue-100 text-blue-700",
  STAFF: "bg-green-100 text-green-700",
  APPROVER: "bg-purple-100 text-purple-700",
  ADMIN: "bg-red-100 text-red-700",
};

const STATUS_BADGE: Record<string, string> = {
  ACTIVE: "bg-emerald-100 text-emerald-700",
  INACTIVE: "bg-gray-100 text-gray-600",
  SUSPENDED: "bg-red-100 text-red-600",
};

type FilterRole = "ALL" | UserRole;

const FILTER_OPTIONS: { value: FilterRole; label: string }[] = [
  { value: "ALL", label: "Tất cả" },
  { value: "STAFF", label: "Nhân viên" },
  { value: "APPROVER", label: "Người duyệt" },
  { value: "STUDENT", label: "Sinh viên" },
  { value: "ADMIN", label: "Quản trị viên" },
];

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  try {
    return format(new Date(iso), "dd/MM/yyyy", { locale: vi });
  } catch {
    return "—";
  }
}

// ── Skeleton components ────────────────────────────────────────────────────────

function StatsSkeleton() {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-6">
      {[0, 1, 2, 3].map((i) => (
        <Skeleton key={i} className="h-24 rounded-xl" />
      ))}
    </div>
  );
}

function TableSkeleton() {
  return (
    <div className="space-y-2">
      {Array.from({ length: 8 }).map((_, i) => (
        <Skeleton key={i} className="h-14 rounded-lg" />
      ))}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function UsersPage() {
  const qc = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<UserRead | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<UserRead | null>(null);
  const [filterRole, setFilterRole] = useState<FilterRole>("ALL");
  const [page, setPage] = useState(1);

  // ── READ ───────────────────────────────────────────────────────────────────
  const { data: usersPage, isLoading } = useQuery({
    queryKey: ["users", filterRole, page],
    queryFn: () =>
      fetchUsers({
        page,
        size: PAGE_SIZE,
        role: filterRole === "ALL" ? undefined : filterRole,
      }),
  });

  const users = usersPage?.items ?? [];
  const total = usersPage?.total ?? 0;
  const totalPages = usersPage?.pages ?? 1;

  // ── Derived stats ──────────────────────────────────────────────────────────
  // Note: stats counts from ALL users (not filtered page) — would need separate query in prod
  const statCards = [
    { label: "Tổng tài khoản", value: total, icon: Users, color: "text-primary" },
    { label: "Nhân viên", value: users.filter((u) => u.role === "STAFF").length, icon: UserCheck, color: "text-green-600" },
    { label: "Người duyệt", value: users.filter((u) => u.role === "APPROVER").length, icon: ShieldCheck, color: "text-purple-600" },
    { label: "Sinh viên", value: users.filter((u) => u.role === "STUDENT").length, icon: BookOpen, color: "text-blue-600" },
  ];

  // ── CREATE ─────────────────────────────────────────────────────────────────
  const createMut = useMutation({
    mutationFn: createUser,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      toast.success("Tạo tài khoản thành công");
      setFormOpen(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  // ── UPDATE ─────────────────────────────────────────────────────────────────
  const updateMut = useMutation({
    mutationFn: ({ id, data }: { id: string; data: UserUpdate }) =>
      updateUser(id, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      toast.success("Cập nhật tài khoản thành công");
      setEditTarget(null);
      setFormOpen(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  // ── DELETE ─────────────────────────────────────────────────────────────────
  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteUser(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      toast.success("Đã vô hiệu hóa tài khoản");
      setDeleteTarget(null);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  // ── Handlers ───────────────────────────────────────────────────────────────
  function handleFormSubmit(data: UserCreate | UserUpdate) {
    if (editTarget) {
      updateMut.mutate({ id: editTarget.id, data: data as UserUpdate });
    } else {
      createMut.mutate(data as UserCreate);
    }
  }

  function handleEdit(user: UserRead) {
    setEditTarget(user);
    setFormOpen(true);
  }

  function handleOpenCreate() {
    setEditTarget(null);
    setFormOpen(true);
  }

  function handleFilterChange(role: FilterRole) {
    setFilterRole(role);
    setPage(1);
  }

  const isMutPending = createMut.isPending || updateMut.isPending;

  // ── Render ─────────────────────────────────────────────────────────────────
  return (
    <>
      {/* Page header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="font-headline text-3xl font-black text-on-surface tracking-tight">
            Quản lý Tài khoản
          </h1>
          <p className="text-sm font-body text-on-surface-variant mt-1">
            Tạo và phân quyền nhân sự — Nhân viên, Người duyệt, Quản trị viên, Sinh viên
          </p>
        </div>
        <Button onClick={handleOpenCreate} className="gap-2">
          <Plus size={16} />
          Thêm tài khoản
        </Button>
      </div>

      {/* Stat cards */}
      {isLoading ? (
        <StatsSkeleton />
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-6">
          {statCards.map(({ label, value, icon: Icon, color }) => (
            <Card key={label} className="rounded-xl shadow-ambient">
              <CardContent className="p-5 flex items-center gap-4">
                <div className="w-11 h-11 rounded-full bg-primary/10 flex items-center justify-center">
                  <Icon size={18} className={color} />
                </div>
                <div>
                  <p className={cn("text-3xl font-headline font-bold leading-none", color)}>
                    {value}
                  </p>
                  <p className="text-xs font-body text-on-surface-variant mt-1">{label}</p>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Filter chips */}
      <div className="flex gap-2 flex-wrap mb-5">
        {FILTER_OPTIONS.map(({ value, label }) => (
          <button
            key={value}
            onClick={() => handleFilterChange(value)}
            className={cn(
              "px-4 py-1.5 rounded-full text-sm font-body transition-colors duration-150",
              filterRole === value
                ? "bg-primary text-on-primary font-semibold"
                : "bg-surface-container text-on-surface-variant hover:bg-surface-container-high"
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {/* User table */}
      {isLoading ? (
        <TableSkeleton />
      ) : users.length === 0 ? (
        <div className="text-center py-16 text-on-surface-variant font-body">
          Chưa có tài khoản nào phù hợp
        </div>
      ) : (
        <div className="bg-surface-container-lowest rounded-xl shadow-ambient overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-surface-container-high">
                <th className="text-left px-4 py-3 font-headline text-xs text-on-surface-variant uppercase tracking-wide">
                  Họ tên / Email
                </th>
                <th className="text-left px-4 py-3 font-headline text-xs text-on-surface-variant uppercase tracking-wide">
                  Vai trò
                </th>
                <th className="text-left px-4 py-3 font-headline text-xs text-on-surface-variant uppercase tracking-wide hidden md:table-cell">
                  Phòng ban
                </th>
                <th className="text-left px-4 py-3 font-headline text-xs text-on-surface-variant uppercase tracking-wide hidden lg:table-cell">
                  Trạng thái
                </th>
                <th className="text-left px-4 py-3 font-headline text-xs text-on-surface-variant uppercase tracking-wide hidden lg:table-cell">
                  Ngày tạo
                </th>
                <th className="px-4 py-3 w-20" />
              </tr>
            </thead>
            <tbody>
              {users.map((user, idx) => (
                <tr
                  key={user.id}
                  className={cn(
                    "border-b border-surface-container transition-colors",
                    idx % 2 === 0
                      ? "bg-surface-container-lowest"
                      : "bg-surface-container/30",
                    "hover:bg-surface-container-low"
                  )}
                >
                  <td className="px-4 py-3">
                    <p className="font-body font-medium text-on-surface">{user.full_name}</p>
                    <p className="text-xs text-on-surface-variant">{user.email}</p>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={cn(
                        "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold",
                        ROLE_BADGE_VARIANT[user.role]
                      )}
                    >
                      {ROLE_LABELS[user.role]}
                    </span>
                  </td>
                  <td className="px-4 py-3 hidden md:table-cell">
                    <span className="text-xs font-body text-on-surface-variant">
                      {user.dept_name ?? "—"}
                    </span>
                  </td>
                  <td className="px-4 py-3 hidden lg:table-cell">
                    <span
                      className={cn(
                        "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold",
                        STATUS_BADGE[user.status] ?? "bg-gray-100 text-gray-600"
                      )}
                    >
                      {user.status === "ACTIVE"
                        ? "Hoạt động"
                        : user.status === "INACTIVE"
                          ? "Vô hiệu"
                          : "Đình chỉ"}
                    </span>
                  </td>
                  <td className="px-4 py-3 hidden lg:table-cell">
                    <span className="text-xs font-body text-on-surface-variant">
                      {formatDate(user.created_at)}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1 justify-end">
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-8 w-8 p-0 rounded-lg"
                        onClick={() => handleEdit(user)}
                        aria-label={`Sửa ${user.full_name}`}
                      >
                        <Pencil size={14} />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-8 w-8 p-0 rounded-lg text-error hover:text-error"
                        onClick={() => setDeleteTarget(user)}
                        aria-label={`Xóa ${user.full_name}`}
                      >
                        <Trash2 size={14} />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="mt-4">
          <PaginationBar
            page={page}
            pages={totalPages}
            onPageChange={setPage}
          />
        </div>
      )}

      {/* Create / Edit modal */}
      {formOpen && (
        <UserFormModal
          initial={editTarget}
          isPending={isMutPending}
          onSubmit={handleFormSubmit}
          onClose={() => {
            setFormOpen(false);
            setEditTarget(null);
          }}
        />
      )}

      {/* Delete confirm dialog */}
      {deleteTarget && (
        <ConfirmDialog
          title="Vô hiệu hóa tài khoản"
          description={`Bạn có chắc muốn vô hiệu hóa tài khoản "${deleteTarget.full_name}" (${deleteTarget.email})? Tài khoản sẽ không thể đăng nhập.`}
          confirmLabel="Vô hiệu hóa"
          isPending={deleteMut.isPending}
          onConfirm={() => deleteMut.mutate(deleteTarget.id)}
          onCancel={() => setDeleteTarget(null)}
        />
      )}
    </>
  );
}
