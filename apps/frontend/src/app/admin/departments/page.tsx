"use client";

/**
 * SCR-ADM-01 — Department Management page.
 * Admin-only. CRUD table for departments.
 * Design: "The Digital Chancellor" — bento header, tonal table, no hard borders.
 * Rewritten to Dev 1 design system: shadcn components, Tailwind color classes.
 */

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Plus, Pencil, Trash2, Building2, LayoutGrid, BookOpen } from "lucide-react";

import {
  fetchDepartments,
  createDepartment,
  updateDepartment,
  deleteDepartment,
} from "@/services/departments";
import type { DepartmentRead, DepartmentCreate, DepartmentType } from "@/types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { DepartmentFormModal } from "./DepartmentFormModal";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { PaginationBar } from "@/components/ui/PaginationBar";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

// ── Constants ──────────────────────────────────────────────────────────────────

const DEPT_TYPE_LABELS: Record<DepartmentType, string> = {
  OFFICE: "Phòng ban",
  FACULTY: "Khoa / Bộ môn",
};

const PAGE_SIZE = 10;

// ── Skeleton loading ───────────────────────────────────────────────────────────

function StatsSkeleton() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} className="h-28 rounded-xl" />
      ))}
    </div>
  );
}

function TableSkeleton() {
  return (
    <div className="space-y-0">
      <Skeleton className="h-11 rounded-none rounded-t-xl" />
      {Array.from({ length: 6 }).map((_, i) => (
        <div
          key={i}
          className={cn(
            "flex items-center gap-4 px-4 py-3",
            i % 2 === 0 ? "bg-surface-container-lowest" : "bg-surface-container-low"
          )}
        >
          <Skeleton className="h-4 flex-1" />
          <Skeleton className="h-4 w-24" />
          <Skeleton className="h-5 w-20 rounded-full" />
          <Skeleton className="h-4 w-24" />
          <div className="flex gap-2">
            <Skeleton className="h-7 w-7 rounded-lg" />
            <Skeleton className="h-7 w-7 rounded-lg" />
          </div>
        </div>
      ))}
    </div>
  );
}

// ── Stat Card ─────────────────────────────────────────────────────────────────

interface SmallStatCardProps {
  label: string;
  value: number;
  icon: React.ReactNode;
}

function SmallStatCard({ label, value, icon }: SmallStatCardProps) {
  return (
    <Card className="rounded-xl shadow-ambient">
      <CardContent className="p-5 flex items-center gap-4">
        <div className="w-11 h-11 rounded-full bg-primary/10 flex items-center justify-center text-primary flex-shrink-0">
          {icon}
        </div>
        <div>
          <p className="text-3xl font-headline font-bold text-primary leading-none">
            {value}
          </p>
          <p className="text-xs font-body text-on-surface-variant mt-1">{label}</p>
        </div>
      </CardContent>
    </Card>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function DepartmentsPage() {
  const qc = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<DepartmentRead | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DepartmentRead | null>(null);
  const [page, setPage] = useState(1);
  const [filterType, setFilterType] = useState<"ALL" | DepartmentType>("ALL");

  const { data: departments = [], isLoading } = useQuery({
    queryKey: ["departments"],
    queryFn: () => fetchDepartments(),
  });

  const createMut = useMutation({
    mutationFn: createDepartment,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["departments"] });
      toast.success("Tạo phòng ban thành công");
      setFormOpen(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  const updateMut = useMutation({
    mutationFn: ({ id, data }: { id: string; data: DepartmentCreate }) =>
      updateDepartment(id, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["departments"] });
      toast.success("Cập nhật thành công");
      setEditTarget(null);
      setFormOpen(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteDepartment(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["departments"] });
      toast.success("Đã xóa phòng ban");
      setDeleteTarget(null);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  function openCreate() {
    setEditTarget(null);
    setFormOpen(true);
  }

  function openEdit(dept: DepartmentRead) {
    setEditTarget(dept);
    setFormOpen(true);
  }

  function handleFormSubmit(data: DepartmentCreate) {
    if (editTarget) {
      updateMut.mutate({ id: editTarget.id, data });
    } else {
      createMut.mutate(data);
    }
  }

  const isMutating = createMut.isPending || updateMut.isPending;

  // Derived metrics
  const facultyCount = departments.filter((d) => d.type === "FACULTY").length;
  const officeCount = departments.filter((d) => d.type === "OFFICE").length;

  // Filter + pagination
  const filtered =
    filterType === "ALL"
      ? departments
      : departments.filter((d) => d.type === filterType);
  const totalPages = Math.ceil(filtered.length / PAGE_SIZE);
  const paginated = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const filterChips: { label: string; value: "ALL" | DepartmentType }[] = [
    { label: "Tất cả", value: "ALL" },
    { label: "Phòng ban", value: "OFFICE" },
    { label: "Khoa", value: "FACULTY" },
  ];

  return (
    <>
      <div className="max-w-5xl mx-auto px-6 py-8">
        {/* ── Page header ──────────────────────────────────────────────── */}
        <div className="flex items-start justify-between gap-4 mb-6">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
              <Building2 size={20} />
            </div>
            <div>
              <h1 className="font-headline text-2xl font-bold text-on-surface">
                Quản lý Phòng ban
              </h1>
              <p className="text-sm font-body text-on-surface-variant mt-0.5">
                Danh sách các phòng ban và khoa trong trường
              </p>
            </div>
          </div>
          <Button onClick={openCreate} className="flex-shrink-0">
            <Plus size={16} />
            Thêm phòng ban
          </Button>
        </div>

        {/* ── Stat cards ───────────────────────────────────────────────── */}
        {isLoading ? (
          <StatsSkeleton />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
            <SmallStatCard
              label="Tổng phòng ban"
              value={departments.length}
              icon={<Building2 size={18} />}
            />
            <SmallStatCard
              label="Văn phòng"
              value={officeCount}
              icon={<LayoutGrid size={18} />}
            />
            <SmallStatCard
              label="Khoa bộ môn"
              value={facultyCount}
              icon={<BookOpen size={18} />}
            />
          </div>
        )}

        {/* ── Filter chips ─────────────────────────────────────────────── */}
        <div className="flex flex-wrap gap-2 mb-4" role="group" aria-label="Lọc loại phòng ban">
          {filterChips.map((chip) => {
            const isActive = filterType === chip.value;
            return (
              <Button
                key={chip.value}
                variant={isActive ? "default" : "outline"}
                size="sm"
                onClick={() => {
                  setFilterType(chip.value);
                  setPage(1);
                }}
                aria-pressed={isActive}
              >
                {chip.label}
              </Button>
            );
          })}
        </div>

        {/* ── Table ───────────────────────────────────────────────────── */}
        <Card className="rounded-xl shadow-ambient overflow-hidden p-0">
          {isLoading ? (
            <TableSkeleton />
          ) : (
            <>
              <table className="w-full text-sm font-body">
                <thead>
                  <tr className="bg-surface-container">
                    <th className="text-left px-4 py-3 text-xs uppercase tracking-widest font-semibold text-on-surface-variant">
                      Tên phòng ban
                    </th>
                    <th className="text-left px-4 py-3 text-xs uppercase tracking-widest font-semibold text-on-surface-variant">
                      Mã code
                    </th>
                    <th className="text-left px-4 py-3 text-xs uppercase tracking-widest font-semibold text-on-surface-variant">
                      Loại
                    </th>
                    <th className="text-left px-4 py-3 text-xs uppercase tracking-widest font-semibold text-on-surface-variant">
                      Ngày tạo
                    </th>
                    <th className="px-4 py-3 w-24 text-right text-xs uppercase tracking-widest font-semibold text-on-surface-variant">
                      Hành động
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {paginated.length === 0 && (
                    <tr>
                      <td
                        colSpan={5}
                        className="text-center py-14 text-on-surface-variant font-body"
                      >
                        Chưa có phòng ban nào. Hãy thêm mới.
                      </td>
                    </tr>
                  )}
                  {paginated.map((dept, idx) => (
                    <tr
                      key={dept.id}
                      className={cn(
                        "transition-colors duration-150 hover:bg-surface-container",
                        idx % 2 === 0
                          ? "bg-surface-container-lowest"
                          : "bg-surface-container-low"
                      )}
                    >
                      <td className="px-4 py-3 font-medium text-on-surface">
                        {dept.name}
                      </td>
                      <td className="px-4 py-3">
                        <code className="px-2 py-0.5 rounded bg-surface-container-high text-primary text-xs font-mono">
                          {dept.code}
                        </code>
                      </td>
                      <td className="px-4 py-3">
                        <Badge
                          variant={dept.type === "FACULTY" ? "default" : "pending"}
                        >
                          {DEPT_TYPE_LABELS[dept.type]}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-xs text-on-surface-variant">
                        {new Date(dept.created_at).toLocaleDateString("vi-VN")}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-1 justify-end">
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-7 w-7 p-0 rounded-lg"
                            onClick={() => openEdit(dept)}
                            aria-label={`Sửa ${dept.name}`}
                          >
                            <Pencil size={14} />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-7 w-7 p-0 rounded-lg text-error hover:text-error"
                            onClick={() => setDeleteTarget(dept)}
                            aria-label={`Xóa ${dept.name}`}
                          >
                            <Trash2 size={14} />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {/* Pagination */}
              {filtered.length > PAGE_SIZE && (
                <div className="px-4 py-3 bg-surface-container-low">
                  <PaginationBar
                    page={page}
                    pages={totalPages}
                    onPageChange={setPage}
                  />
                </div>
              )}
            </>
          )}
        </Card>
      </div>

      {/* Create / Edit modal */}
      {formOpen && (
        <DepartmentFormModal
          initial={editTarget}
          isPending={isMutating}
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
          title="Xóa phòng ban"
          description={`Bạn có chắc muốn xóa "${deleteTarget.name}"? Thao tác này không thể hoàn tác.`}
          confirmLabel="Xóa"
          destructive
          isPending={deleteMut.isPending}
          onConfirm={() => deleteMut.mutate(deleteTarget.id)}
          onCancel={() => setDeleteTarget(null)}
        />
      )}
    </>
  );
}
