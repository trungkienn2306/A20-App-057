"use client";

/**
 * SCR-STF-02 — Split-Screen Document Review Panel.
 * Left: PDF/file viewer.
 * Right: Extracted data form + AI analysis panel.
 * AI confidence < 0.5 → red border warning on right panel.
 * Keyboard: Tab navigates fields, Enter submits current action.
 *
 * Rewritten to Dev 1 design system: shadcn components, Tailwind color
 * classes, min-h-screen instead of height:100vh inline style.
 * Business logic preserved 100%.
 */

import { useState, useCallback, useEffect, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useParams, useRouter } from "next/navigation";
import toast from "react-hot-toast";
import {
  ArrowLeft,
  Bot,
  CheckCircle,
  XCircle,
  RotateCcw,
  ShieldAlert,
  FileText,
  Download,
  ExternalLink,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { vi } from "date-fns/locale";
import ReactMarkdown from "react-markdown";

import { fetchDocumentById, submitWorkflowAction } from "@/services/documents";
import type {
  ApprovalAction,
  ApprovalHistoryEntry,
  DocumentDetail,
} from "@/types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/cn";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Label } from "@/components/ui/label";

import { RejectDialog } from "./RejectDialog";
import { StudentSISPanel } from "./StudentSISPanel";

// ── Inline components (no custom imports for PageHeader, SurfaceCard, etc.) ────

const STATUS_LABELS: Record<string, string> = {
  SUBMITTED: "Đã nộp",
  PENDING_AI: "AI đang xử lý",
  PROCESSING: "Đang xử lý",
  NEEDS_UPDATE: "Cần bổ sung",
  REJECTED: "Đã từ chối",
  APPROVED_FINAL: "Đã duyệt",
  INVALID_IMAGE_REJECTED: "Ảnh không hợp lệ",
  PENDING_REVIEW_MANUAL: "Chờ duyệt thủ công",
};

type StatusBadgeVariant =
  | "pending"
  | "processing"
  | "approved"
  | "rejected"
  | "pending_ai"
  | "outline";

function getStatusVariant(status: string): StatusBadgeVariant {
  if (status === "SUBMITTED" || status === "PENDING_REVIEW_MANUAL") return "pending";
  if (status === "PENDING_AI") return "pending_ai";
  if (status.startsWith("ROUTED_STEP_") || status === "PROCESSING") return "processing";
  if (status === "APPROVED_FINAL") return "approved";
  if (status === "REJECTED" || status === "INVALID_IMAGE_REJECTED") return "rejected";
  return "outline";
}

// ── WorkflowTimeline steps mapping ────────────────────────────────────────────

type TimelineStatus = "completed" | "active" | "pending";

interface TimelineStep {
  label: string;
  status: TimelineStatus;
  timestamp?: string;
  description?: string;
}

function mapHistoryToTimeline(history: ApprovalHistoryEntry[]): TimelineStep[] {
  return history.map((entry) => ({
    label: entry.actor_name,
    status:
      entry.action === "APPROVED" || entry.action === "VERIFIED"
        ? "completed"
        : "pending",
    timestamp: formatDistanceToNow(new Date(entry.created_at), {
      addSuffix: true,
      locale: vi,
    }),
    description: entry.comment ?? undefined,
  }));
}

// ── Confirm dialog (inline) ───────────────────────────────────────────────────

interface ConfirmDialogProps {
  title: string;
  description: string;
  confirmLabel: string;
  isPending: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

function ConfirmDialog({
  title,
  description,
  confirmLabel,
  isPending,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onCancel();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onCancel]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="w-full max-w-md bg-surface-container-lowest rounded-xl shadow-ambient-lg p-6 space-y-4">
        <div>
          <h2 className="font-headline text-base font-bold text-on-surface">{title}</h2>
          <p className="text-sm text-on-surface-variant mt-1 font-body">{description}</p>
        </div>
        <div className="flex gap-3 justify-end">
          <Button variant="outline" onClick={onCancel} disabled={isPending}>
            Hủy
          </Button>
          <Button onClick={onConfirm} disabled={isPending}>
            {isPending ? "Đang xử lý..." : confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}

// ── File viewer ───────────────────────────────────────────────────────────────

/** Extract a clean lowercase extension from a URL (ignores query params). */
function extractFileExtension(url: string): string {
  try {
    const pathname = new URL(url).pathname;
    return pathname.split(".").pop()?.toLowerCase() ?? "";
  } catch {
    return url.split("?")[0].split(".").pop()?.toLowerCase() ?? "";
  }
}

/** File types the browser can render inline without a plugin. */
const PREVIEWABLE_EXTENSIONS = new Set(["pdf", "png", "jpg", "jpeg", "gif", "webp", "svg"]);

/** Fallback UI for files that cannot be previewed inline (e.g. DOCX). */
function DownloadFallback({ fileUrl, label = "Tài liệu hồ sơ" }: { fileUrl: string; label?: string }) {
  const ext = extractFileExtension(fileUrl).toUpperCase() || "FILE";
  return (
    <div className="flex flex-col items-center justify-center h-full p-8 gap-4">
      <div className="w-16 h-16 rounded-full bg-surface-container flex items-center justify-center">
        <FileText size={28} className="text-on-surface-variant" />
      </div>
      <div className="text-center space-y-1">
        <p className="text-sm font-medium text-on-surface font-body">{label}</p>
        <p className="text-xs text-on-surface-variant font-body">
          Định dạng {ext} — không thể xem trước trong trình duyệt.
        </p>
      </div>
      <div className="flex gap-3">
        <a
          href={fileUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary text-on-primary text-sm font-medium hover:bg-primary/90 transition-colors"
        >
          <ExternalLink size={15} />
          Mở trong tab mới
        </a>
        <a
          href={fileUrl}
          download
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-surface-container-high text-on-surface text-sm font-medium hover:bg-surface-container transition-colors"
        >
          <Download size={15} />
          Tải xuống
        </a>
      </div>
    </div>
  );
}

function FileViewer({ fileUrl }: { fileUrl: string }) {
  // Validate URL against trusted origins to prevent javascript:/data: XSS vectors.
  const isSafeUrl =
    fileUrl.startsWith("http://") || fileUrl.startsWith("https://");

  if (!isSafeUrl) {
    return (
      <div className="flex flex-col items-center justify-center h-full p-8 gap-3">
        <div className="w-12 h-12 rounded-full bg-surface-container flex items-center justify-center">
          <FileText size={20} className="text-on-surface-variant" />
        </div>
        <p className="text-sm text-on-surface-variant font-body text-center">
          Không thể hiển thị tài liệu (URL không hợp lệ).
        </p>
      </div>
    );
  }

  const ext = extractFileExtension(fileUrl);
  const isPdf = ext === "pdf";

  // Files that cannot be rendered inline (e.g. docx, xlsx) → download fallback
  if (!PREVIEWABLE_EXTENSIONS.has(ext) && ext !== "") {
    return <DownloadFallback fileUrl={fileUrl} />;
  }

  return (
    <div className="h-full flex flex-col">
      {/* Open-in-new-tab toolbar for all previewable files */}
      <div className="flex justify-end px-3 py-1.5 border-b border-surface-container bg-surface-container-low">
        <a
          href={fileUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 text-xs text-on-surface-variant hover:text-primary transition-colors"
        >
          <ExternalLink size={13} />
          Mở trong tab mới
        </a>
      </div>
      <div className="flex-1">
        {isPdf ? (
          // Use <object> instead of <iframe sandbox> for PDFs from MinIO.
          // <object> does not require sandbox flags and loads cross-origin
          // presigned URLs (http://localhost:9000/...) correctly in the browser.
          // Fallback link is displayed when the browser blocks inline PDF.
          <object
            data={fileUrl}
            type="application/pdf"
            className="w-full h-full min-h-screen"
            aria-label="Tài liệu hồ sơ PDF"
          >
            <DownloadFallback fileUrl={fileUrl} label="PDF không hiển thị được — mở bằng nút bên dưới" />
          </object>
        ) : (
          <div className="flex items-center justify-center h-full p-8 bg-surface-container-low">
            <object
              data={fileUrl}
              type="image/*"
              className="max-w-full max-h-full object-contain rounded-lg shadow-lg border border-surface-container"
              aria-label="Tài liệu hồ sơ"
            >
              <DownloadFallback fileUrl={fileUrl} label="Không thể hiển thị ảnh trực tiếp" />
            </object>
          </div>
        )}
      </div>
      <div className="p-4 bg-surface border-t border-surface-container flex justify-center">
        <Button
          variant="outline"
          size="sm"
          onClick={() => window.open(fileUrl, "_blank")}
          className="gap-2"
        >
          <FileText size={16} />
          Mở trong tab mới / Tải xuống
        </Button>
      </div>
    </div>
  );
}

// ── E-Form attachments panel ──────────────────────────────────────────────────

interface EFormField {
  id: string;
  label: string;
  type: string;
}

interface EFormAttachmentsProps {
  formData: Record<string, unknown>;
  formSchema: { fields: EFormField[] } | null;
}

function EFormAttachments({ formData, formSchema }: EFormAttachmentsProps) {
  const [selectedIndex, setSelectedIndex] = useState(0);
  const fileFields = (formSchema?.fields ?? []).filter(
    (f) => f.type === "FILE_UPLOAD"
  );

  // Fallback: detect by value shape when schema not available
  const fileEntries: Array<{ label: string; url: string }> = fileFields.length
    ? fileFields.flatMap((f) => {
        const val = formData[f.id];
        if (typeof val === "string" && val.startsWith("http")) {
          return [{ label: f.label, url: val }];
        }
        if (Array.isArray(val)) {
          return val.flatMap((item, index) =>
            typeof item === "string" && item.startsWith("http")
              ? [{ label: `${f.label} (${index + 1})`, url: item }]
              : []
          );
        }
        return [];
      })
    : Object.entries(formData).flatMap(([key, val]) => {
        if (typeof val === "string" && val.startsWith("http")) {
          return [{ label: key, url: val }];
        }
        if (Array.isArray(val)) {
          return val.flatMap((item, index) =>
            typeof item === "string" && item.startsWith("http")
              ? [{ label: `${key} (${index + 1})`, url: item }]
              : []
          );
        }
        return [];
      });

  useEffect(() => {
    if (selectedIndex >= fileEntries.length) {
      setSelectedIndex(0);
    }
  }, [fileEntries.length, selectedIndex]);

  if (fileEntries.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-full p-8 gap-3">
        <div className="w-12 h-12 rounded-full bg-surface-container flex items-center justify-center">
          <FileText size={20} className="text-on-surface-variant" />
        </div>
        <p className="text-sm text-on-surface-variant font-body text-center">
          Hồ sơ điện tử — không có tệp minh chứng đính kèm.
        </p>
      </div>
    );
  }

  // If only one file, preview it inline; otherwise show a list
  if (fileEntries.length === 1) {
    const { label, url } = fileEntries[0];
    const ext = extractFileExtension(url);
    const isPdf = ext === "pdf";
    const isImage = ["png", "jpg", "jpeg", "gif", "webp", "svg"].includes(ext);
    return (
      <div className="h-full flex flex-col">
        <div className="px-4 py-2 border-b border-surface-container text-xs text-on-surface-variant font-medium bg-surface-container-low">
          {label}
        </div>
        <div className="flex-1">
          {isPdf ? (
            <object
              data={url}
              type="application/pdf"
              className="w-full h-full min-h-screen"
              aria-label={label}
            >
              <DownloadFallback fileUrl={url} label={label} />
            </object>
          ) : isImage ? (
            <div className="flex items-center justify-center h-full p-8">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={url}
                alt={label}
                className="max-w-full max-h-full object-contain rounded-lg shadow-ambient"
              />
            </div>
          ) : (
            <DownloadFallback fileUrl={url} label={label} />
          )}
        </div>
      </div>
    );
  }

  // Multiple files — selector + preview
  const selectedFile = fileEntries[selectedIndex];

  return (
    <div className="h-full flex flex-col">
      <div className="px-4 py-3 border-b border-surface-container bg-surface-container-low">
        <p className="text-xs font-medium text-on-surface-variant mb-2">
          Tệp minh chứng ({fileEntries.length})
        </p>
        <select
          value={String(selectedIndex)}
          onChange={(e) => setSelectedIndex(Number(e.target.value))}
          className="w-full rounded-md border border-surface-container-high bg-surface px-2 py-1.5 text-sm text-on-surface"
        >
          {fileEntries.map(({ label }, index) => (
            <option key={`${label}-${index}`} value={String(index)}>
              {`Tệp ${index + 1}: ${label}`}
            </option>
          ))}
        </select>
      </div>
      <div className="flex-1 min-h-0">
        <div className="px-4 py-2 border-b border-surface-container text-xs text-on-surface-variant font-medium bg-surface-container-low">
          {selectedFile?.label}
        </div>
        {selectedFile ? (
          <FileViewer fileUrl={selectedFile.url} />
        ) : (
          <div className="p-4 text-sm text-on-surface-variant">Không có tệp để hiển thị.</div>
        )}
      </div>
    </div>
  );
}

// ── AI Confidence Section ─────────────────────────────────────────────────────

interface AiConfidenceSectionProps {
  confidence: number | null;
  isLowConfidence: boolean;
}

function AiConfidenceSection({
  confidence,
  isLowConfidence,
}: AiConfidenceSectionProps) {
  if (confidence === null) return null;

  const pct = Math.round(confidence * 100);
  const scoreColorClass =
    confidence >= 0.8
      ? "text-emerald-600"
      : confidence >= 0.5
      ? "text-amber-600"
      : "text-red-600";

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <Bot size={16} className="text-primary" />
        <h3 className="font-headline font-semibold text-lg text-on-surface">
          Phân tích AI
        </h3>
      </div>

      <div className="flex items-end gap-3">
        <span className={cn("font-headline font-black leading-none text-4xl", scoreColorClass)}>
          {pct}%
        </span>
        <span className="text-sm text-on-surface-variant mb-1 font-body">
          độ tin cậy
        </span>
      </div>

      {/* Low confidence warning banner */}
      {isLowConfidence && (
        <div className="flex items-start gap-2 p-3 rounded-lg bg-red-50">
          <ShieldAlert
            size={15}
            className="text-red-600 flex-shrink-0 mt-0.5"
          />
          <p className="text-xs font-semibold text-red-700">
            ⚠️ Dữ liệu cần xác minh thủ công
          </p>
        </div>
      )}
    </div>
  );
}

// ── Extracted Data Panel ──────────────────────────────────────────────────────

interface ExtractedDataField {
  value: unknown;
  confidence?: number;
}

function ExtractedDataPanel({
  extractedData,
  isLowConfidence,
}: {
  extractedData: Record<string, unknown> | null;
  isLowConfidence: boolean;
}) {
  return (
    <Card
      className={cn(
        "rounded-xl shadow-ambient",
        isLowConfidence ? "ring-2 ring-red-400" : ""
      )}
    >
      <CardContent className="p-4">
        <h3 className="font-headline font-semibold text-sm text-on-surface mb-4">
          Dữ liệu trích xuất (OCR/AI)
        </h3>

        {!extractedData || Object.keys(extractedData).length === 0 ? (
          <p className="text-xs text-on-surface-variant font-body">
            Chưa có dữ liệu trích xuất.
          </p>
        ) : (
          <dl className="space-y-3">
            {Object.entries(extractedData).map(([key, raw]) => {
              if (key === "ai_result") {
                const aiResultStr = String(raw || "").replace(/\\n/g, "\n");
                const acceptedVal = extractedData["accepted"];
                return (
                  <div key={key} className="mt-4 border-t border-surface-container pt-3 w-full">
                    <dt className="text-xs uppercase tracking-wider font-semibold text-primary font-body mb-2 flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <Bot size={14} />
                        Phân tích hồ sơ (AI)
                      </div>
                      {acceptedVal !== undefined && (
                        <Badge variant={acceptedVal ? "success" : "rejected"} className="text-[10px] py-0 h-4 uppercase">
                          {acceptedVal ? "AI Khuyên Duyệt" : "AI Khuyên Từ Chối"}
                        </Badge>
                      )}
                    </dt>
                    <dd className="rounded-lg bg-primary/5 border border-primary/10 p-4 w-full">
                      <div className="text-sm text-on-surface font-body prose prose-sm max-w-none prose-p:my-2 prose-headings:mb-2 prose-strong:text-primary prose-ul:my-2 prose-li:my-1 whitespace-pre-wrap">
                        <ReactMarkdown>{aiResultStr}</ReactMarkdown>
                      </div>
                    </dd>
                  </div>
                );
              }

              if (key === "accepted") return null;
              const displayKey = key.replace(/_/g, " ");
              
              const isFieldObj =
                typeof raw === "object" && raw !== null && "value" in raw;
              const fieldValue = isFieldObj
                ? (raw as ExtractedDataField).value
                : raw;
              const fieldConfidence = isFieldObj
                ? (raw as ExtractedDataField).confidence
                : undefined;
              const isUncertain =
                fieldConfidence !== undefined && fieldConfidence < 0.5;

              return (
                <div key={key}>
                  <dt className="text-xs uppercase tracking-wider font-semibold text-on-surface-variant font-body">
                    {displayKey}
                  </dt>
                  <dd
                    className={cn(
                      "text-sm mt-1 px-3 py-2 rounded-lg bg-surface-container text-on-surface font-body",
                      isUncertain ? "border-b-2 border-amber-400" : ""
                    )}
                  >
                    {typeof fieldValue === "object"
                      ? JSON.stringify(fieldValue)
                      : String(fieldValue ?? "—")}
                    {fieldConfidence !== undefined && (
                      <span
                        className={cn(
                          "ml-2 text-xs",
                          fieldConfidence >= 0.5
                            ? "text-emerald-600"
                            : "text-amber-600"
                        )}
                      >
                        ({Math.round(fieldConfidence * 100)}%)
                      </span>
                    )}
                  </dd>
                </div>
              );
            })}
          </dl>
        )}
      </CardContent>
    </Card>
  );
}

// ── External Context Panel (SIS/HRM) ──────────────────────────────────────────

function ExternalContextPanel({
  context,
}: {
  context: Record<string, unknown>;
}) {
  return (
    <Card className="rounded-xl shadow-ambient">
      <CardContent className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Bot size={15} className="text-primary" />
          <h3 className="font-headline font-semibold text-sm text-on-surface">
            Thông tin từ SIS / HRM
          </h3>
        </div>
        <dl className="space-y-1.5">
          {Object.entries(context).map(([key, value]) => (
            <div key={key} className="flex justify-between gap-2">
              <dt className="text-xs text-on-surface-variant font-body">{key}</dt>
              <dd className="text-xs font-medium text-right text-on-surface font-body">
                {String(value ?? "—")}
              </dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}

// ── Workflow timeline (inline) ────────────────────────────────────────────────

function WorkflowTimelinePanel({ steps }: { steps: TimelineStep[] }) {
  return (
    <Card className="rounded-xl shadow-ambient">
      <CardContent className="p-4">
        <h3 className="font-headline font-semibold text-sm text-on-surface mb-4">
          Lịch sử xử lý
        </h3>
        <ol className="relative space-y-4">
          {steps.map((step, idx) => (
            <li key={idx} className="flex gap-3">
              {/* Dot */}
              <div className="flex flex-col items-center">
                <div
                  className={cn(
                    "w-3 h-3 rounded-full flex-shrink-0 mt-0.5",
                    step.status === "completed"
                      ? "bg-emerald-500"
                      : step.status === "active"
                      ? "bg-primary"
                      : "bg-surface-container-high"
                  )}
                />
                {idx < steps.length - 1 && (
                  <div className="w-0.5 flex-1 bg-surface-container-high mt-1" />
                )}
              </div>
              {/* Content */}
              <div className="pb-4">
                <p className="font-headline font-semibold text-xs text-on-surface">
                  {step.label}
                </p>
                {step.timestamp && (
                  <p className="text-xs text-on-surface-variant font-body mt-0.5">
                    {step.timestamp}
                  </p>
                )}
                {step.description && (
                  <p className="text-xs text-on-surface-variant font-body mt-1 italic">
                    {step.description}
                  </p>
                )}
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}

// ── Loading / Error states ────────────────────────────────────────────────────

function LoadingState() {
  return (
    <div className="flex min-h-screen bg-surface">
      {/* Left panel skeleton */}
      <div className="flex-1 p-4">
        <Skeleton className="w-full h-full rounded-xl min-h-96" />
      </div>
      {/* Right panel skeleton */}
      <div className="w-96 flex-shrink-0 p-6 space-y-4">
        <Skeleton className="h-8 rounded-lg w-48" />
        <Skeleton className="h-6 rounded-full w-24" />
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-48 rounded-xl" />
        <Skeleton className="h-10 rounded-xl" />
      </div>
    </div>
  );
}

function ErrorState({ onBack }: { onBack: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center min-h-screen gap-4 bg-surface">
      <Card className="rounded-xl shadow-ambient">
        <CardContent className="p-8 text-center space-y-4">
          <p className="font-headline font-semibold text-on-surface">
            Không tìm thấy hồ sơ hoặc bạn không có quyền truy cập.
          </p>
          <Button onClick={onBack}>
            <ArrowLeft size={16} />
            Quay lại
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function DocumentReviewPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const [rejectDialogOpen, setRejectDialogOpen] = useState(false);
  const [revisionDialogOpen, setRevisionDialogOpen] = useState(false);
  const [approveConfirmOpen, setApproveConfirmOpen] = useState(false);
  const approveButtonRef = useRef<HTMLButtonElement>(null);

  const { data: doc, isLoading, isError } = useQuery({
    queryKey: ["documents", id],
    queryFn: () => fetchDocumentById(id),
  });

  const actionMut = useMutation({
    mutationFn: ({
      action,
      comment,
    }: {
      action: ApprovalAction;
      comment?: string;
    }) => submitWorkflowAction(id, { action, comment }),
    onSuccess: (updatedDoc) => {
      qc.setQueryData(["documents", id], updatedDoc);
      qc.invalidateQueries({ queryKey: ["documents", "staff-grouped"] });
      toast.success("Đã xử lý hồ sơ thành công");
      setRejectDialogOpen(false);
      setRevisionDialogOpen(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  const handleApprove = useCallback(() => {
    actionMut.mutate({ action: "APPROVED" });
  }, [actionMut]);

  const handleVerify = useCallback(() => {
    actionMut.mutate({ action: "VERIFIED" });
  }, [actionMut]);

  // Keyboard shortcuts: Enter → open approve confirm dialog (when no other dialog open)
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (rejectDialogOpen || revisionDialogOpen || approveConfirmOpen) return;
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      if (e.key === "Enter" && !e.shiftKey && approveButtonRef.current) {
        e.preventDefault();
        setApproveConfirmOpen(true);
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [rejectDialogOpen, revisionDialogOpen, approveConfirmOpen]);

  if (isLoading) return <LoadingState />;
  if (isError || !doc) return <ErrorState onBack={() => router.back()} />;

  const confidence = doc.ai_confidence ?? null;
  const isLowConfidence = confidence !== null && confidence < 0.5;
  const isActionable = ![
    "APPROVED_FINAL",
    "REJECTED",
    "INVALID_IMAGE_REJECTED",
  ].includes(doc.status);
  const totalSteps = doc.workflow_progress?.length ?? 0;
  const currentStepIndex = doc.current_step_index ?? 0;
  const isLastStep =
    totalSteps > 0 && currentStepIndex === totalSteps - 1;
  const timelineSteps = mapHistoryToTimeline(doc.routing_history);

  return (
    <div className="flex flex-col min-h-screen bg-surface">
      {/* ── Top navigation bar ───────────────────────────────────────────── */}
      <header className="flex items-center justify-between px-6 py-3 flex-shrink-0 bg-surface-container-lowest shadow-ambient">
        <div className="flex items-center gap-3">
          {/* Back button */}
          <Button
            variant="ghost"
            size="sm"
            onClick={() => router.back()}
            aria-label="Quay lại"
            className="gap-1.5"
          >
            <ArrowLeft size={18} />
            <span className="hidden sm:inline text-sm">Quay lại</span>
          </Button>

          {/* Divider */}
          <div
            className="w-px h-6 flex-shrink-0 bg-surface-container-high"
            aria-hidden="true"
          />

          {/* Doc info */}
          <div>
            <p className="font-headline text-sm font-semibold text-on-surface">
              {doc.doc_type_name}
            </p>
            <div className="flex items-center gap-2 mt-0.5">
              <Badge variant={getStatusVariant(doc.status)}>
                {STATUS_LABELS[doc.status] ?? doc.status}
              </Badge>
              <span className="text-xs text-on-surface-variant font-body">
                Bước {currentStepIndex + 1}
              </span>
              {confidence !== null && (
                <span className="text-xs px-2 py-0.5 rounded-full bg-primary/10 text-primary font-body">
                  AI {Math.round(confidence * 100)}%
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Action buttons (top nav — desktop) */}
        {isActionable && (
          <div className="hidden sm:flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setRevisionDialogOpen(true)}
              disabled={actionMut.isPending}
              aria-label="Yêu cầu bổ sung hồ sơ"
              className="gap-1.5"
            >
              <RotateCcw size={15} />
              <span>Yêu cầu bổ sung</span>
            </Button>

            <Button
              variant="destructive"
              size="sm"
              onClick={() => setRejectDialogOpen(true)}
              disabled={actionMut.isPending}
              className="gap-1.5"
            >
              <XCircle size={15} />
              <span>Từ chối</span>
            </Button>

            <Button
              ref={approveButtonRef}
              size="sm"
              onClick={() => setApproveConfirmOpen(true)}
              disabled={actionMut.isPending}
              className="gap-1.5"
            >
              <CheckCircle size={15} />
              {actionMut.isPending
                ? "Đang xử lý..."
                : isLastStep
                ? "Phê duyệt cuối"
                : "Xác nhận & chuyển tiếp"}
              <kbd className="text-xs px-1 py-0.5 rounded font-mono bg-white/20 hidden sm:inline-block" style={{ fontSize: "0.65rem" }}>
                Enter
              </kbd>
            </Button>
          </div>
        )}
      </header>

      {/* ── Split screen body ────────────────────────────────────────────── */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left panel: File viewer */}
        <div className="flex-1 overflow-auto bg-surface-container-low border-r border-surface-container">
          {doc.file_url ? (
          <FileViewer fileUrl={doc.file_url} />
          ) : (
            <EFormAttachments
              formData={(doc.form_data as Record<string, unknown>) ?? {}}
              formSchema={doc.form_schema ?? null}
            />
          )}
        </div>

        {/* Right panel: Data + analysis */}
        <div className="w-96 flex-shrink-0 overflow-y-auto bg-surface">
          <div className="p-6 space-y-4">
            {/* AI confidence */}
            {confidence !== null && (
              <AiConfidenceSection
                confidence={confidence}
                isLowConfidence={isLowConfidence}
              />
            )}

            {/* Extracted data */}
            <ExtractedDataPanel
              extractedData={doc.extracted_data}
              isLowConfidence={isLowConfidence}
            />

            {/* External context (SIS/HRM) */}
            {doc.external_context && (
              <ExternalContextPanel context={doc.external_context} />
            )}

            {/* Student SIS panel — real-time lookup from integration layer */}
            {typeof doc.external_context?.student_id === "string" && (
              <StudentSISPanel
                studentId={doc.external_context.student_id}
                className="mt-0"
              />
            )}

            {/* Workflow timeline from approval history */}
            {doc.routing_history.length > 0 && (
              <WorkflowTimelinePanel steps={timelineSteps} />
            )}

            {/* Mobile action buttons — shown below content on small screens */}
            {isActionable && (
              <div className="sm:hidden space-y-2 pt-2">
                <Button
                  ref={approveButtonRef}
                  className="w-full gap-2"
                  onClick={() => setApproveConfirmOpen(true)}
                  disabled={actionMut.isPending}
                >
                  <CheckCircle size={16} />
                  {isLastStep ? "Phê duyệt cuối" : "Xác nhận & chuyển tiếp"}
                </Button>
                <Button
                  variant="destructive"
                  className="w-full gap-2"
                  onClick={() => setRejectDialogOpen(true)}
                  disabled={actionMut.isPending}
                >
                  <XCircle size={16} />
                  Từ chối
                </Button>
                <Button
                  variant="outline"
                  className="w-full gap-2"
                  onClick={() => setRevisionDialogOpen(true)}
                  disabled={actionMut.isPending}
                >
                  <RotateCcw size={16} />
                  Yêu cầu bổ sung
                </Button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ── Reject dialog ────────────────────────────────────────────────── */}
      {rejectDialogOpen && (
        <RejectDialog
          title="Từ chối hồ sơ"
          action="REJECTED"
          isPending={actionMut.isPending}
          onSubmit={(comment) =>
            actionMut.mutate({ action: "REJECTED", comment })
          }
          onClose={() => setRejectDialogOpen(false)}
        />
      )}

      {/* ── Request revision dialog ──────────────────────────────────────── */}
      {revisionDialogOpen && (
        <RejectDialog
          title="Yêu cầu bổ sung"
          action="REQUEST_REVISION"
          isPending={actionMut.isPending}
          onSubmit={(comment) =>
            actionMut.mutate({ action: "REQUEST_REVISION", comment })
          }
          onClose={() => setRevisionDialogOpen(false)}
        />
      )}

      {/* ── Approve confirmation dialog ──────────────────────────────────── */}
      {approveConfirmOpen && (
        <ConfirmDialog
          title={
            isLastStep ? "Xác nhận phê duyệt cuối" : "Xác nhận chuyển tiếp"
          }
          description={
            isLastStep
              ? "Hành động này sẽ phê duyệt hồ sơ và không thể hoàn tác. Bạn có chắc chắn muốn tiếp tục?"
              : "Hồ sơ sẽ được xác nhận và chuyển sang bước tiếp theo. Bạn có chắc chắn?"
          }
          confirmLabel={isLastStep ? "Phê duyệt" : "Xác nhận & chuyển tiếp"}
          isPending={actionMut.isPending}
          onConfirm={() => {
            setApproveConfirmOpen(false);
            if (isLastStep) handleApprove();
            else handleVerify();
          }}
          onCancel={() => setApproveConfirmOpen(false)}
        />
      )}
    </div>
  );
}
