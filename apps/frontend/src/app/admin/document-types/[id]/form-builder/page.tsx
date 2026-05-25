"use client";

/**
 * SCR-ADM-02 — Form Builder Page.
 * Admin configures dynamic form fields for a Document Type.
 *
 * Ground Truth §4: Form schema = array of FormField objects stored in
 * doc_type.form_schema.fields. Types: SHORT_TEXT, PARAGRAPH, NUMBER, DATE,
 * EMAIL, SINGLE_CHOICE, MULTI_CHOICE, DROPDOWN, SCALE, FILE_UPLOAD.
 *
 * Uses useFieldArray for live editing. Saves via PUT /admin/document-types/:id/form-schema.
 */

import { useState, useEffect, useRef } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm, useFieldArray, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import toast from "react-hot-toast";
import {
  Plus,
  Trash2,
  GripVertical,
  ArrowLeft,
  Save,
  Upload,
  Eye,
  FileText,
} from "lucide-react";

import {
  fetchAdminDocumentTypeById,
  updateFormSchema,
  uploadSampleFile,
  getSamplePresignedUrl,
  deleteSample,
} from "@/services/documentTypes";
import type { FormField, FormFieldType } from "@/types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/cn";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { FormPreviewPanel } from "@/components/forms/FormPreviewPanel";

// ── Constants ──────────────────────────────────────────────────────────────────

const FIELD_TYPE_OPTIONS: { value: FormFieldType; label: string }[] = [
  { value: "SHORT_TEXT", label: "Văn bản ngắn" },
  { value: "PARAGRAPH", label: "Đoạn văn" },
  { value: "NUMBER", label: "Số" },
  { value: "DATE", label: "Ngày tháng" },
  { value: "EMAIL", label: "Email" },
  { value: "SINGLE_CHOICE", label: "Chọn một (Radio)" },
  { value: "MULTI_CHOICE", label: "Chọn nhiều (Checkbox)" },
  { value: "DROPDOWN", label: "Dropdown" },
  { value: "SCALE", label: "Thang điểm (Slider)" },
  { value: "FILE_UPLOAD", label: "Tải tệp lên" },
];

const FIELD_TYPE_ICONS: Record<FormFieldType, string> = {
  SHORT_TEXT: "Aa",
  PARAGRAPH: "¶",
  NUMBER: "123",
  DATE: "📅",
  EMAIL: "@",
  SINGLE_CHOICE: "◉",
  MULTI_CHOICE: "☑",
  DROPDOWN: "▼",
  SCALE: "⟷",
  FILE_UPLOAD: "📎",
};

const HAS_OPTIONS: FormFieldType[] = ["SINGLE_CHOICE", "MULTI_CHOICE", "DROPDOWN"];

// ── Zod schema ─────────────────────────────────────────────────────────────────

const fieldSchema = z.object({
  id: z.string().min(1, "Field ID không được trống"),
  type: z.enum([
    "SHORT_TEXT", "PARAGRAPH", "NUMBER", "DATE", "EMAIL",
    "SINGLE_CHOICE", "MULTI_CHOICE", "DROPDOWN", "SCALE", "FILE_UPLOAD",
  ] as const),
  label: z.string().min(1, "Nhãn không được trống").max(200),
  required: z.boolean(),
  placeholder: z.string().max(200).optional(),
  options: z.string().optional(), // stored as newline-separated, transformed on save
  max_length: z.number().int().min(1).max(10000).optional(),
  min: z.number().int().min(0).optional(),
  max: z.number().int().min(1).optional(),
  accept: z.string().optional(),
  allow_multiple: z.boolean().optional(),
});

const formBuilderSchema = z.object({
  fields: z.array(fieldSchema).min(1, "Cần ít nhất 1 trường"),
});

type FieldFormValues = z.infer<typeof fieldSchema>;
type FormBuilderValues = z.infer<typeof formBuilderSchema>;

// ── Helper: generate unique field ID ──────────────────────────────────────────

function generateFieldId(label: string, index: number): string {
  const slug = label
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "_")
    .replace(/_+/g, "_")
    .replace(/^_|_$/g, "")
    .slice(0, 30);
  return slug || `field_${index + 1}`;
}

// ── FieldConfigPanel ──────────────────────────────────────────────────────────

interface FieldConfigPanelProps {
  index: number;
  fieldValues: FieldFormValues;
  onUpdate: (index: number, key: string, value: unknown) => void;
  onRemove: (index: number) => void;
  disableRemove: boolean;
}

function FieldConfigPanel({
  index,
  fieldValues,
  onUpdate,
  onRemove,
  disableRemove,
}: FieldConfigPanelProps) {
  const [isExpanded, setIsExpanded] = useState(true);
  const hasOptions = HAS_OPTIONS.includes(fieldValues.type as FormFieldType);
  const isScale = fieldValues.type === "SCALE";
  const isText = ["SHORT_TEXT", "PARAGRAPH"].includes(fieldValues.type);
  const isFile = fieldValues.type === "FILE_UPLOAD";

  return (
    <div className="border border-surface-container-high rounded-xl overflow-hidden">
      {/* Field header */}
      <div
        className={cn(
          "flex items-center gap-3 px-4 py-3 cursor-pointer transition-colors",
          isExpanded ? "bg-surface-container-low" : "bg-surface-container/40 hover:bg-surface-container-low"
        )}
        onClick={() => setIsExpanded((v) => !v)}
      >
        <GripVertical size={16} className="text-on-surface-variant cursor-grab flex-shrink-0" />
        <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center text-xs font-bold text-primary flex-shrink-0">
          {FIELD_TYPE_ICONS[fieldValues.type as FormFieldType] ?? "?"}
        </div>
        <div className="flex-1 min-w-0">
          <p className="font-body font-medium text-sm text-on-surface truncate">
            {fieldValues.label || `Trường ${index + 1}`}
          </p>
          <p className="text-xs text-on-surface-variant">
            {FIELD_TYPE_OPTIONS.find((o) => o.value === fieldValues.type)?.label ?? fieldValues.type}
            {fieldValues.required && <span className="ml-1 text-error">*</span>}
          </p>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 w-7 p-0 rounded-lg text-error hover:text-error"
            onClick={(e) => { e.stopPropagation(); onRemove(index); }}
            disabled={disableRemove}
            aria-label={`Xóa trường ${index + 1}`}
          >
            <Trash2 size={14} />
          </Button>
        </div>
      </div>

      {/* Field config body */}
      {isExpanded && (
        <div className="px-4 py-4 grid grid-cols-1 sm:grid-cols-2 gap-4 bg-surface-container-lowest">
          {/* Label */}
          <div className="space-y-1.5 col-span-full sm:col-span-1">
            <Label className="text-xs">
              Nhãn hiển thị <span className="text-error">*</span>
            </Label>
            <Input
              value={fieldValues.label}
              onChange={(e) => {
                onUpdate(index, "label", e.target.value);
                // Auto-set ID from label if current ID looks auto-generated
                if (!fieldValues.id || fieldValues.id.startsWith("field_")) {
                  onUpdate(index, "id", generateFieldId(e.target.value, index));
                }
              }}
              placeholder="VD: Họ và tên"
              className="h-9 text-sm"
            />
          </div>

          {/* Field type */}
          <div className="space-y-1.5">
            <Label className="text-xs">Loại trường</Label>
            <Select
              value={fieldValues.type}
              onValueChange={(val) => onUpdate(index, "type", val)}
            >
              <SelectTrigger className="h-9 text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {FIELD_TYPE_OPTIONS.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value} className="text-xs">
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* Required toggle */}
          <label className="flex items-center gap-2 cursor-pointer col-span-full sm:col-span-1">
            <input
              type="checkbox"
              checked={fieldValues.required}
              onChange={(e) => onUpdate(index, "required", e.target.checked)}
              className="w-4 h-4 rounded accent-primary"
            />
            <span className="text-xs font-body text-on-surface-variant">Bắt buộc điền</span>
          </label>

          {/* Placeholder — for text types */}
          {!hasOptions && !isScale && !isFile && (
            <div className="space-y-1.5 col-span-full">
              <Label className="text-xs">Placeholder (gợi ý)</Label>
              <Input
                value={fieldValues.placeholder ?? ""}
                onChange={(e) => onUpdate(index, "placeholder", e.target.value)}
                placeholder="Văn bản gợi ý khi chưa nhập..."
                className="h-9 text-sm"
              />
            </div>
          )}

          {/* Max length — for text types */}
          {isText && (
            <div className="space-y-1.5">
              <Label className="text-xs">Độ dài tối đa (ký tự)</Label>
              <Input
                type="number"
                value={fieldValues.max_length ?? ""}
                onChange={(e) =>
                  onUpdate(index, "max_length", e.target.value ? Number(e.target.value) : undefined)
                }
                placeholder="VD: 500"
                className="h-9 text-sm"
              />
            </div>
          )}

          {/* Options — for choice/dropdown types */}
          {hasOptions && (
            <div className="space-y-1.5 col-span-full">
              <Label className="text-xs">
                Các lựa chọn <span className="text-error">*</span>{" "}
                <span className="text-on-surface-variant font-normal">(mỗi dòng 1 lựa chọn)</span>
              </Label>
              <textarea
                value={fieldValues.options ?? ""}
                onChange={(e) => onUpdate(index, "options", e.target.value)}
                placeholder={"Lựa chọn 1\nLựa chọn 2\nLựa chọn 3"}
                rows={4}
                className={cn(
                  "w-full rounded-lg px-3 py-2 text-sm font-body resize-none",
                  "bg-surface-container text-on-surface placeholder:text-on-surface-variant",
                  "border-0 outline-none ring-1 ring-surface-container-high",
                  "focus:ring-primary/40 transition-shadow"
                )}
              />
            </div>
          )}

          {/* Scale min/max */}
          {isScale && (
            <>
              <div className="space-y-1.5">
                <Label className="text-xs">Giá trị nhỏ nhất</Label>
                <Input
                  type="number"
                  value={fieldValues.min ?? 1}
                  onChange={(e) => onUpdate(index, "min", Number(e.target.value))}
                  className="h-9 text-sm"
                />
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs">Giá trị lớn nhất</Label>
                <Input
                  type="number"
                  value={fieldValues.max ?? 10}
                  onChange={(e) => onUpdate(index, "max", Number(e.target.value))}
                  className="h-9 text-sm"
                />
              </div>
            </>
          )}

          {/* File accept */}
          {isFile && (
            <div className="space-y-1.5 col-span-full">
              <Label className="text-xs">Định dạng cho phép</Label>
              <Input
                value={fieldValues.accept ?? ""}
                onChange={(e) => onUpdate(index, "accept", e.target.value)}
                placeholder=".pdf,.jpg,.png"
                className="h-9 text-sm"
              />
              <p className="text-xs text-on-surface-variant font-body">
                VD: .pdf,.doc,.jpg — để trống để không giới hạn
              </p>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(fieldValues.allow_multiple)}
                  onChange={(e) => onUpdate(index, "allow_multiple", e.target.checked)}
                  className="w-4 h-4 rounded accent-primary"
                />
                <span className="text-xs font-body text-on-surface-variant">
                  Cho phép chọn nhiều tệp
                </span>
              </label>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function FormBuilderPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();

  // ── Fetch document type ───────────────────────────────────────────────────
  const { data: docType, isLoading } = useQuery({
    queryKey: ["document-type", id],
    queryFn: () => fetchAdminDocumentTypeById(id),
  });

  // ── Form setup ────────────────────────────────────────────────────────────
  const { control, handleSubmit, setValue, formState: { errors } } =
    useForm<FormBuilderValues>({
      resolver: zodResolver(formBuilderSchema),
      defaultValues: { fields: [] },
    });

  const { fields, append, remove } = useFieldArray({ control, name: "fields" });
  // useWatch subscribes to re-renders on every field change → realtime preview
  const watchedFields = useWatch({ control, name: "fields" }) ?? [];

  // Populate form from existing form_schema
  useEffect(() => {
    if (!docType) return;
    const existingFields = docType.form_schema?.fields ?? [];
    if (existingFields.length > 0) {
      setValue(
        "fields",
        existingFields.map((f) => ({
          ...f,
          options: f.options?.join("\n") ?? "",
          placeholder: f.placeholder ?? "",
          accept: f.accept ?? "",
          allow_multiple: f.allow_multiple ?? false,
          max_length: f.max_length,
          min: f.min,
          max: f.max,
        }))
      );
    }
  }, [docType, setValue]);

  // ── Sample file mutations ──────────────────────────────────────────────────
  const fileRef = useRef<HTMLInputElement>(null);
  const [isUploading, setIsUploading] = useState(false);

  const uploadMut = useMutation({
    mutationFn: (file: File) => uploadSampleFile(id, file),
    onMutate: () => setIsUploading(true),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["document-type", id] });
      qc.invalidateQueries({ queryKey: ["document-types"] });
      toast.success("Đã upload file mẫu, đang xử lý AI...");
      setIsUploading(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Upload thất bại");
      setIsUploading(false);
    },
  });

  const deleteSampleMut = useMutation({
    mutationFn: () => deleteSample(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["document-type", id] });
      qc.invalidateQueries({ queryKey: ["document-types"] });
      toast.success("Đã xóa file mẫu");
    },
    onError: () => toast.error("Xóa thất bại"),
  });

  // ── Save form schema mutation ──────────────────────────────────────────────
  const saveMut = useMutation({
    mutationFn: (values: FormBuilderValues) => {
      const formFields: FormField[] = values.fields.map((f) => ({
        id: f.id,
        type: f.type as FormFieldType,
        label: f.label,
        required: f.required,
        placeholder: f.placeholder || undefined,
        options: HAS_OPTIONS.includes(f.type as FormFieldType)
          ? (f.options ?? "")
              .split("\n")
              .map((o) => o.trim())
              .filter(Boolean)
          : undefined,
        max_length: f.max_length || undefined,
        min: f.min,
        max: f.max,
        accept: f.accept || undefined,
        allow_multiple: f.type === "FILE_UPLOAD" ? Boolean(f.allow_multiple) : undefined,
      }));
      return updateFormSchema(id, { fields: formFields });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["document-type", id] });
      qc.invalidateQueries({ queryKey: ["document-types-upload"] });
      toast.success("Lưu cấu hình biểu mẫu thành công");
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  // ── Field update helper ───────────────────────────────────────────────────
  function handleFieldUpdate(index: number, key: string, value: unknown) {
    setValue(`fields.${index}.${key as keyof FieldFormValues}` as Parameters<typeof setValue>[0], value as never);
  }

  function addField() {
    const newIndex = fields.length;
    append({
      id: `field_${newIndex + 1}`,
      type: "SHORT_TEXT",
      label: "",
      required: false,
      placeholder: "",
      options: "",
      allow_multiple: false,
    });
  }

  // ── Loading state ─────────────────────────────────────────────────────────
  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-6 w-40" />
        <div className="space-y-3 mt-6">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
      </div>
    );
  }

  if (!docType) return null;

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div>
      {/* Back nav */}
      <button
        onClick={() => router.back()}
        className="flex items-center gap-1 text-sm text-on-surface-variant hover:text-primary mb-6 transition-colors font-body"
      >
        <ArrowLeft size={16} />
        Quay lại
      </button>

      {/* Two-column layout */}
      <div className="flex gap-6 h-[calc(100vh-120px)]">
        {/* LEFT — Config panel */}
        <div className="w-1/2 overflow-y-auto pr-2 min-w-0">
          {/* Panel header */}
          <div className="flex items-start justify-between mb-6 gap-4">
            <div>
              <h1 className="font-headline text-2xl font-black text-on-surface tracking-tight">
                Form Builder
              </h1>
              <p className="text-sm font-body text-on-surface-variant mt-1">
                {docType.name} — cấu hình các trường biểu mẫu sinh viên sẽ điền
              </p>
            </div>
            <Button
              size="sm"
              className="gap-1 flex-shrink-0"
              disabled={saveMut.isPending}
              onClick={handleSubmit((v) => saveMut.mutate(v))}
            >
              <Save size={14} />
              {saveMut.isPending ? "Đang lưu..." : "Lưu biểu mẫu"}
            </Button>
          </div>

          {/* ── Sample file section ──────────────────────────────────── */}
          <div className="mb-6 rounded-xl border border-surface-container-high bg-surface-container-lowest p-4">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <FileText size={15} className="text-primary" />
                <span className="text-sm font-headline font-semibold text-on-surface">
                  Tài liệu mẫu
                </span>
                {docType.sample_status === "READY" && (
                  <span className="text-xs text-green-600 font-body">● Sẵn sàng</span>
                )}
                {docType.sample_status === "PROCESSING" && (
                  <span className="text-xs text-yellow-600 font-body">● Đang xử lý...</span>
                )}
                {docType.sample_status === "FAILED" && (
                  <span className="text-xs text-red-500 font-body">● Xử lý thất bại</span>
                )}
              </div>

              {/* Upload button */}
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="text-xs gap-1.5"
                disabled={isUploading}
                onClick={() => fileRef.current?.click()}
              >
                <Upload size={13} />
                {isUploading ? "Đang tải..." : docType.sample_markdown_url ? "Upload lại" : "Upload mẫu"}
              </Button>
              <input
                ref={fileRef}
                type="file"
                accept=".pdf,.jpg,.jpeg,.png"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) uploadMut.mutate(f);
                  e.target.value = "";
                }}
              />
            </div>

            {docType.sample_markdown_url ? (
              <div className="flex items-center gap-2 flex-wrap">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="text-xs gap-1.5 h-8"
                  onClick={async () => {
                    try {
                      const url = await getSamplePresignedUrl(id);
                      window.open(url, "_blank");
                    } catch {
                      toast.error("Không lấy được link xem file");
                    }
                  }}
                >
                  <Eye size={13} />
                  Xem mẫu
                </Button>

                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="text-xs gap-1.5 h-8 text-red-500 hover:text-red-600"
                  disabled={deleteSampleMut.isPending}
                  onClick={() => {
                    if (confirm(`Xóa file mẫu của "${docType.name}"?`)) {
                      deleteSampleMut.mutate();
                    }
                  }}
                >
                  <Trash2 size={13} />
                  Xóa mẫu
                </Button>
              </div>
            ) : (
              <p className="text-xs text-on-surface-variant font-body">
                Chưa có file mẫu. Upload file PDF/ảnh để AI trích xuất markdown mẫu.
              </p>
            )}
          </div>

          {/* Validation error at form level */}
          {typeof errors.fields?.message === "string" && (
            <p className="text-xs text-error font-body mb-4">{errors.fields.message}</p>
          )}

          {/* Fields list */}
          <form onSubmit={handleSubmit((v) => saveMut.mutate(v))} noValidate>
            <div className="space-y-3">
              {fields.length === 0 ? (
                <div className="text-center py-16 text-on-surface-variant font-body">
                  <p className="text-sm">Chưa có trường nào. Nhấn &ldquo;Thêm trường&rdquo; để bắt đầu.</p>
                </div>
              ) : (
                fields.map((field, index) => (
                  <FieldConfigPanel
                    key={field.id}
                    index={index}
                    fieldValues={watchedFields[index] ?? {
                      id: field.id,
                      type: "SHORT_TEXT",
                      label: "",
                      required: false,
                    }}
                    onUpdate={handleFieldUpdate}
                    onRemove={remove}
                    disableRemove={fields.length === 1}
                  />
                ))
              )}
            </div>

            {/* Add field button */}
            <Button
              type="button"
              variant="outline"
              className="w-full mt-4 gap-2"
              onClick={addField}
            >
              <Plus size={16} />
              Thêm trường
            </Button>

            {/* Footer save */}
            {fields.length > 0 && (
              <div className="flex justify-end mt-6 pt-4 border-t border-surface-container-high">
                <Button type="submit" disabled={saveMut.isPending} className="gap-2">
                  <Save size={16} />
                  {saveMut.isPending ? "Đang lưu..." : "Lưu biểu mẫu"}
                </Button>
              </div>
            )}
          </form>
        </div>

        {/* RIGHT — Preview panel (hidden on mobile/tablet) */}
        <div className="hidden lg:block w-1/2 sticky top-0 h-full min-w-0">
          <FormPreviewPanel fields={watchedFields} docTypeName={docType.name} />
        </div>
      </div>
    </div>
  );
}
