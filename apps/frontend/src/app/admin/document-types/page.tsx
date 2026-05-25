"use client";

/**
 * SCR-ADM-02 — Document Types management page.
 * Admin-only. Lists doc types with SLA info and workflow step count.
 * Sample management (upload/view/delete) moved to form-builder page.
 */

import { useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Plus, FileText, Settings, Pencil, Clock, LayoutList } from "lucide-react";

import {
  fetchAdminDocumentTypes,
  createDocumentType,
  updateDocumentType,
} from "@/services/documentTypes";
import type { DocumentTypeRead, DocumentTypeCreate } from "@/types";
import { ApiError } from "@/lib/api-client";
import { DocumentTypeFormModal } from "./DocumentTypeFormModal";
import { WorkflowBuilderModal } from "./WorkflowBuilderModal";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

// ── Skeleton loading ───────────────────────────────────────────────────────────

function StatsSkeleton() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-6">
      <Skeleton className="h-28 rounded-xl" />
      <Skeleton className="h-28 rounded-xl" />
    </div>
  );
}

function CardSkeleton() {
  return (
    <div className="flex flex-col gap-3">
      {Array.from({ length: 4 }).map((_, i) => (
        <Skeleton key={i} className="h-20 rounded-xl" />
      ))}
    </div>
  );
}

// ── Stat Card ─────────────────────────────────────────────────────────────────

interface StatCardProps {
  label: string;
  value: string | number;
  unit?: string;
  subtitle: string;
  icon: React.ReactNode;
}

function StatCard({ label, value, unit, subtitle, icon }: StatCardProps) {
  return (
    <Card className="rounded-xl shadow-ambient">
      <CardContent className="p-5 flex items-center gap-4">
        <div className="w-11 h-11 rounded-full bg-primary/10 flex items-center justify-center text-primary flex-shrink-0">
          {icon}
        </div>
        <div>
          <p className="text-xs font-body font-semibold uppercase tracking-widest text-on-surface-variant/75 mb-1">
            {label}
          </p>
          <div className="flex items-baseline gap-1">
            <span className="text-3xl font-headline font-bold text-primary leading-none">
              {value}
            </span>
            {unit && (
              <span className="text-base font-semibold text-on-surface-variant">{unit}</span>
            )}
          </div>
          <p className="text-xs font-body text-on-surface-variant mt-0.5">{subtitle}</p>
        </div>
      </CardContent>
    </Card>
  );
}

// ── DocTypeCard ────────────────────────────────────────────────────────────────

const SAMPLE_STATUS_LABEL: Record<string, string> = {
  NONE: "",
  PROCESSING: "Đang xử lý...",
  READY: "Mẫu sẵn sàng",
  FAILED: "Xử lý thất bại",
};

interface DocTypeCardProps {
  dt: DocumentTypeRead;
  onEdit: () => void;
  onWorkflow: () => void;
}

function DocTypeCard({ dt, onEdit, onWorkflow }: DocTypeCardProps) {
  const sampleStatus = dt.sample_status ?? "NONE";

  return (
    <Card className="rounded-xl shadow-ambient hover:shadow-ambient-lg transition-shadow duration-300 p-0">
      <CardContent className="flex items-center gap-4 px-5 py-4">
        {/* Icon */}
        <div className="flex-shrink-0 w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center text-primary">
          <FileText size={18} />
        </div>

        {/* Content */}
        <div className="flex-1 min-w-0">
          <p className="font-headline font-semibold text-on-surface truncate">{dt.name}</p>
          <div className="flex items-center gap-3 mt-1">
            <Badge variant="outline" className="flex items-center gap-1 text-xs">
              <Clock size={11} />
              Thời gian xử lý: {dt.sla_hours}h
            </Badge>
            <span className="text-xs font-body text-on-surface-variant">
              {dt.workflow_steps.length} bước phê duyệt
            </span>
            {sampleStatus !== "NONE" && (
              <span className={`text-xs font-body ${
                sampleStatus === "READY" ? "text-green-600" :
                sampleStatus === "FAILED" ? "text-red-500" : "text-yellow-600"
              }`}>
                {SAMPLE_STATUS_LABEL[sampleStatus] ?? sampleStatus}
              </span>
            )}
          </div>
        </div>

        {/* Actions */}
        <div className="flex items-center gap-2 flex-shrink-0">
          <Button variant="ghost" size="sm" className="text-xs gap-1.5" onClick={onEdit}>
            <Pencil size={13} />
            Sửa
          </Button>
          <Button variant="ghost" size="sm" className="text-xs gap-1.5" onClick={onWorkflow}>
            <Settings size={13} />
            Quy trình
          </Button>
          <Button variant="ghost" size="sm" className="text-xs gap-1.5" asChild>
            <Link href={`/admin/document-types/${dt.id}/form-builder`}>
              <LayoutList size={13} />
              Biểu mẫu
            </Link>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function DocumentTypesPage() {
  const qc = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<DocumentTypeRead | null>(null);
  const [workflowTarget, setWorkflowTarget] = useState<DocumentTypeRead | null>(null);
  const [filterChip, setFilterChip] = useState("__all__");

  const { data: docTypes = [], isLoading } = useQuery({
    queryKey: ["document-types"],
    queryFn: fetchAdminDocumentTypes,
  });

  function primeDocumentTypeCaches(updated: DocumentTypeRead) {
    qc.setQueryData<DocumentTypeRead[]>(["document-types"], (prev = []) =>
      prev.map((item) => (item.id === updated.id ? updated : item)),
    );
    qc.setQueryData<DocumentTypeRead[]>(["document-types-upload"], (prev = []) =>
      prev.map((item) => (item.id === updated.id ? updated : item)),
    );
    qc.setQueryData<DocumentTypeRead>(["document-type", updated.id], updated);
  }

  async function refreshDocumentTypeQueries(docTypeId?: string) {
    const invalidations = [
      qc.invalidateQueries({ queryKey: ["document-types"] }),
      qc.invalidateQueries({ queryKey: ["document-types-upload"] }),
    ];

    if (docTypeId) {
      invalidations.push(
        qc.invalidateQueries({ queryKey: ["document-type", docTypeId] }),
      );
    }

    await Promise.all(invalidations);
  }

  const createMut = useMutation({
    mutationFn: createDocumentType,
    onSuccess: async () => {
      await refreshDocumentTypeQueries();
      setFilterChip("__all__");
      toast.success("Tạo loại hồ sơ thành công");
      setFormOpen(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  const updateMut = useMutation({
    mutationFn: ({ id, data }: { id: string; data: DocumentTypeCreate }) =>
      updateDocumentType(id, data),
    onSuccess: async (updated) => {
      primeDocumentTypeCaches(updated);
      await refreshDocumentTypeQueries(updated.id);
      toast.success("Cập nhật thành công");
      setEditTarget(null);
      setFormOpen(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  function handleFormSubmit(data: DocumentTypeCreate) {
    if (editTarget) {
      updateMut.mutate({ id: editTarget.id, data });
    } else {
      createMut.mutate(data);
    }
  }

  const isMutating = createMut.isPending || updateMut.isPending;
  const avgSla = Math.round(
    docTypes.reduce((s, d) => s + d.sla_hours, 0) / (docTypes.length || 1)
  );
  const chipOptions = [
    { label: "Tất cả", value: "__all__" },
    ...docTypes.slice(0, 6).map((d) => ({ label: d.name, value: d.id })),
  ];
  const displayed =
    filterChip === "__all__" ? docTypes : docTypes.filter((d) => d.id === filterChip);

  return (
    <>
      <div className="max-w-5xl mx-auto px-6 py-8">
        {/* Header */}
        <div className="flex items-start justify-between gap-4 mb-6">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary">
              <FileText size={20} />
            </div>
            <div>
              <h1 className="font-headline text-2xl font-bold text-on-surface">
                Loại Hồ sơ &amp; Quy trình
              </h1>
              <p className="text-sm font-body text-on-surface-variant mt-0.5">
                Cấu hình loại hồ sơ và luồng phê duyệt N-bước
              </p>
            </div>
          </div>
          <Button className="flex-shrink-0" onClick={() => { setEditTarget(null); setFormOpen(true); }}>
            <Plus size={16} />
            Thêm loại hồ sơ
          </Button>
        </div>

        {/* Stat cards */}
        {isLoading ? <StatsSkeleton /> : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-6">
            <StatCard label="Tổng loại hồ sơ" value={docTypes.length} subtitle="Đang hoạt động" icon={<FileText size={18} />} />
            <StatCard label="Thời gian xử lý trung bình" value={avgSla} unit="h" subtitle="Thời gian xử lý" icon={<Clock size={18} />} />
          </div>
        )}

        {/* Filter chips */}
        {!isLoading && docTypes.length > 0 && (
          <div className="flex flex-wrap gap-2 mb-4" role="group" aria-label="Bộ lọc loại hồ sơ">
            {chipOptions.map((chip) => (
              <Button
                key={chip.value}
                variant={filterChip === chip.value ? "default" : "outline"}
                size="sm"
                onClick={() => setFilterChip(chip.value)}
                aria-pressed={filterChip === chip.value}
              >
                {chip.label}
              </Button>
            ))}
          </div>
        )}

        {/* Card list */}
        {isLoading ? <CardSkeleton /> : (
          <div className="flex flex-col gap-3">
            {displayed.length === 0 && (
              <div className="text-center py-16 text-on-surface-variant font-body">
                Chưa có loại hồ sơ nào. Hãy thêm mới.
              </div>
            )}
            {displayed.map((dt) => (
              <DocTypeCard
                key={dt.id}
                dt={dt}
                onEdit={() => { setEditTarget(dt); setFormOpen(true); }}
                onWorkflow={() => setWorkflowTarget(dt)}
              />
            ))}
          </div>
        )}
      </div>

      {formOpen && (
        <DocumentTypeFormModal
          initial={editTarget}
          isPending={isMutating}
          onSubmit={handleFormSubmit}
          onClose={() => { setFormOpen(false); setEditTarget(null); }}
        />
      )}

      {workflowTarget && (
        <WorkflowBuilderModal
          docType={workflowTarget}
          onSaved={async (updatedDocType) => {
            primeDocumentTypeCaches(updatedDocType);
            await refreshDocumentTypeQueries(updatedDocType.id);
          }}
          onClose={() => {
            setWorkflowTarget(null);
          }}
        />
      )}
    </>
  );
}