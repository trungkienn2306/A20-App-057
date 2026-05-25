"use client"

import { useState, useMemo, useEffect, useRef } from "react"
import { useRouter } from "next/navigation"
import { useQuery } from "@tanstack/react-query"
import { FormProvider, useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"

import { FieldRenderer } from "@/components/forms/FieldRenderer"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"
import { Upload, FileText, X, Eye, Download } from "lucide-react"
import { submitEForm, uploadDocument } from "@/services/documents"
import { normalizeFieldsFromDocType, buildZodSchema } from "@/lib/form-schema"
import { fetchDocumentTypeById, fetchDocumentTypes, getPublicSamplePresignedUrl } from "@/services/documentTypes"
import toast from "react-hot-toast"

const ALLOWED_TYPES = [".jpg", ".jpeg", ".png", ".pdf"]
const ALLOWED_MIME = ["image/jpeg", "image/png", "application/pdf"]

interface DocumentUploadFormProps {
  onDocumentTypeChange?: (documentTypeId: string) => void
  onSuccess?: (documentId: string) => void
}

export function DocumentUploadForm({ onDocumentTypeChange, onSuccess }: DocumentUploadFormProps) {
  const router = useRouter()
  const [documentTypeId, setDocumentTypeId] = useState("")
  const [typeError, setTypeError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isSubmittingWithFile, setIsSubmittingWithFile] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  // Scan file state (bắt buộc khi loại đơn có tài liệu mẫu)
  const [scanFile, setScanFile] = useState<File | null>(null)
  const [scanFileError, setScanFileError] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const {
    data: documentTypes = [],
    isLoading: isLoadingDocumentTypes,
  } = useQuery({
    queryKey: ["document-types-upload"],
    queryFn: fetchDocumentTypes,
    staleTime: 0,
    refetchOnMount: "always",
  })

  const { data: selectedDocType, isLoading: isLoadingDocType } = useQuery({
    queryKey: ["document-type", documentTypeId],
    queryFn: () => fetchDocumentTypeById(documentTypeId),
    enabled: !!documentTypeId,
    staleTime: 0,
    refetchOnMount: "always",
  })

  // Loại đơn yêu cầu upload scan khi có tài liệu mẫu đã READY
  const requiresScan = selectedDocType?.sample_status === "READY"

  const fields = useMemo(
    () => (selectedDocType ? normalizeFieldsFromDocType(selectedDocType) : []),
    [selectedDocType],
  )
  const hasFormFields = fields.length > 0
  const schema = useMemo(() => buildZodSchema(fields), [fields])

  const methods = useForm({
    resolver: hasFormFields ? zodResolver(schema) : undefined,
    mode: "onSubmit",
  })

  useEffect(() => {
    methods.reset({})
    setScanFile(null)
    setScanFileError(null)
  }, [documentTypeId, methods])

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    e.target.value = ""
    if (!file) return
    if (!ALLOWED_MIME.includes(file.type)) {
      setScanFileError(`Chỉ chấp nhận file ${ALLOWED_TYPES.join(", ")}`)
      return
    }
    setScanFileError(null)
    setScanFile(file)
  }

  const handleSubmit = async (values: Record<string, unknown>) => {
    setSubmitError(null)

    if (!documentTypeId) {
      setTypeError("Vui lòng chọn loại đơn.")
      return
    }

    if (requiresScan && !scanFile) {
      setScanFileError("Vui lòng đính kèm tài liệu theo mẫu")
      return
    }

    setIsSubmitting(true)
    setIsSubmittingWithFile(!!scanFile)

    try {
      let documentId: string

      if (requiresScan && scanFile) {
        // Gửi qua uploadDocument (có scan file)
        const formData = hasFormFields ? values : undefined
        const result = await uploadDocument({
          file: scanFile,
          doc_type_id: documentTypeId,
          form_data: formData as Record<string, unknown> | undefined,
        })
        documentId = result.document_id
      } else {
        // Không có scan → dùng eForm thông thường
        const result = await submitEForm({ doc_type_id: documentTypeId, values, fields })
        documentId = result.document_id
      }

      if (onSuccess) {
        onSuccess(documentId)
      } else {
        router.push("/student/documents")
      }
    } catch {
      setSubmitError("Không thể gửi hồ sơ ở thời điểm này. Vui lòng kiểm tra lại thông tin và thử lại.")
    } finally {
      setIsSubmittingWithFile(false)
      setIsSubmitting(false)
    }
  }

  const onFormSubmit = (event: React.FormEvent) => {
    event.preventDefault()
    if (hasFormFields) {
      methods.handleSubmit((data) => handleSubmit(data as Record<string, unknown>))(event)
      return
    }
    handleSubmit({})
  }

  return (
    <FormProvider {...methods}>
      <form onSubmit={onFormSubmit} className="space-y-6">
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_240px] lg:items-start">
          <div className="space-y-2">
            <Label htmlFor="doc-type" className="text-sm font-semibold text-on-surface">
              Loại đơn
            </Label>
            <Select
              value={documentTypeId}
              onValueChange={(value) => {
                setDocumentTypeId(value)
                onDocumentTypeChange?.(value)
                setTypeError(null)
              }}
            >
              <SelectTrigger
                id="doc-type"
                className="h-12 rounded-2xl border-outline-variant/50 bg-surface-container-lowest"
              >
                <SelectValue
                  placeholder={
                    isLoadingDocumentTypes
                      ? "Đang tải loại đơn..."
                      : "Chọn loại đơn để mở đúng biểu mẫu"
                  }
                />
              </SelectTrigger>
              <SelectContent>
                {documentTypes.map((type) => (
                  <SelectItem key={type.id} value={String(type.id)}>
                    {type.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {typeError && <p className="text-xs text-error">{typeError}</p>}
          </div>

          <div className="rounded-[1.25rem] border border-white/70 bg-surface-container-low px-4 py-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-3 text-sm">
                <span className="text-on-surface-variant">Mẫu</span>
                <span className="font-semibold text-on-surface">
                  {selectedDocType?.name ?? "Chưa chọn"}
                </span>
              </div>
              <div className="flex items-center justify-between gap-3 text-sm">
                <span className="text-on-surface-variant">Trường</span>
                <span className="font-semibold text-on-surface">{fields.length}</span>
              </div>
              <div className="flex items-center justify-between gap-3 text-sm">
                <span className="text-on-surface-variant">Thời gian xử lý</span>
                <span className="font-semibold text-on-surface">
                  {selectedDocType ? `${selectedDocType.sla_hours} giờ` : "--"}
                </span>
              </div>
              <div className="flex items-center justify-between gap-3 text-sm">
                <span className="text-on-surface-variant">Bước</span>
                <span className="font-semibold text-on-surface">
                  {selectedDocType?.workflow_steps?.length ?? 0}
                </span>
              </div>
            </div>
          </div>
          
          {selectedDocType?.sample_status === "READY" && selectedDocType.sample_markdown_url && (
            <div className="mt-4 rounded-[1.25rem] border border-primary/20 bg-primary/5 px-4 py-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <FileText size={16} className="text-primary" />
                  <span className="text-sm font-semibold text-primary">Tài liệu mẫu</span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-8 gap-1.5 text-xs text-primary border-primary/20 bg-white hover:bg-primary/10"
                    onClick={async () => {
                      try {
                        const url = await getPublicSamplePresignedUrl(documentTypeId)
                        window.open(url, "_blank")
                      } catch {
                        toast.error("Không lấy được link xem file mẫu")
                      }
                    }}
                  >
                    <Eye size={14} /> Xem mẫu
                  </Button>
                </div>
              </div>
            </div>
          )}
        </div>

        {!documentTypeId && (
          <div className="rounded-[1.5rem] border border-dashed border-outline-variant/40 bg-surface-container-low px-5 py-10 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-3xl bg-primary/10 text-primary">
              <span className="material-symbols-outlined text-[22px]">edit_note</span>
            </div>
            <h3 className="mt-4 font-headline text-xl font-bold tracking-[-0.03em] text-on-surface">
              Chọn loại đơn để mở biểu mẫu
            </h3>
          </div>
        )}

        {documentTypeId && isLoadingDocType && (
          <div className="space-y-4 rounded-[1.5rem] border border-white/70 bg-surface-container-lowest p-5">
            {[0, 1, 2].map((item) => (
              <div key={item} className="space-y-2">
                <Skeleton className="h-4 w-36" />
                <Skeleton className="h-11 w-full rounded-2xl" />
              </div>
            ))}
          </div>
        )}

        {hasFormFields && (
          <div className="rounded-[1.75rem] border border-white/70 bg-white/82 p-5 shadow-[0_20px_52px_-40px_rgba(23,28,33,0.28)]">
            <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="font-headline text-xl font-bold tracking-[-0.03em] text-on-surface">
                  Thông tin biểu mẫu
                </h3>
              </div>
              <div className="flex flex-wrap gap-2">
                <span className="rounded-full bg-primary/8 px-3 py-1.5 text-xs font-medium text-primary">
                  {fields.length} trường
                </span>
              </div>
            </div>

            <div className="space-y-5">
              {fields.map((field) => (
                <FieldRenderer key={field.id} field={field} />
              ))}
            </div>
          </div>
        )}

        {selectedDocType && !hasFormFields && !isLoadingDocType && (
          <div className="rounded-[1.5rem] border border-dashed border-outline-variant/40 bg-surface-container-low px-5 py-8 text-center">
            <p className="font-medium text-on-surface">
              Loại đơn này không có trường bổ sung. Bạn có thể gửi ngay.
            </p>
          </div>
        )}

        {/* Upload scan bắt buộc khi loại đơn có tài liệu mẫu */}
        {requiresScan && (
          <div className="space-y-3 rounded-lg border border-outline-variant/30 bg-surface-container-lowest p-5">
            <div className="flex items-center gap-2">
              <FileText size={15} className="text-primary" />
              <p className="text-sm font-medium text-on-surface">
                Tài liệu đính kèm <span className="text-error">*</span>
              </p>
            </div>
            <p className="text-xs text-on-surface-variant">
              Đính kèm tài liệu theo đúng mẫu quy định. Chấp nhận: {ALLOWED_TYPES.join(", ")}
            </p>

            {scanFile ? (
              <div className="flex items-center gap-3 rounded-lg border border-outline-variant/40 bg-surface-container px-4 py-3">
                <FileText size={16} className="text-primary flex-shrink-0" />
                <span className="flex-1 text-sm text-on-surface truncate">{scanFile.name}</span>
                <button
                  type="button"
                  onClick={() => setScanFile(null)}
                  className="text-on-surface-variant hover:text-error transition-colors"
                  aria-label="Xóa file"
                >
                  <X size={15} />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => fileRef.current?.click()}
                className="flex w-full flex-col items-center gap-2 rounded-lg border-2 border-dashed border-outline-variant/50 px-4 py-6 text-on-surface-variant transition-colors hover:border-primary/50 hover:text-primary"
              >
                <Upload size={22} />
                <span className="text-sm">Nhấn để chọn file</span>
              </button>
            )}

            <input
              ref={fileRef}
              type="file"
              accept={ALLOWED_TYPES.join(",")}
              className="hidden"
              onChange={handleFileChange}
            />

            {scanFileError && <p className="text-xs text-error">{scanFileError}</p>}
          </div>
        )}

        {submitError && (
          <div className="rounded-[1.5rem] border border-rose-200 bg-rose-50/85 px-4 py-4">
            <div className="flex items-start gap-3">
              <span className="material-symbols-outlined mt-0.5 text-[18px] text-rose-700">
                error
              </span>
              <p className="text-sm leading-7 text-rose-800">{submitError}</p>
            </div>
          </div>
        )}

        <div className="flex flex-col gap-3 rounded-[1.5rem] border border-white/70 bg-[linear-gradient(180deg,rgba(0,54,105,0.05),rgba(255,255,255,0.78))] p-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-semibold text-on-surface">Sẵn sàng gửi hồ sơ</p>
          </div>

          <Button type="submit" className={cn("w-full sm:w-auto", isSubmitting && "min-w-48")} disabled={isSubmitting}>
            {isSubmitting ? (
              <>
                <span className="material-symbols-outlined animate-spin text-[18px]">
                  autorenew
                </span>
                {isSubmittingWithFile
                  ? "Đang tải tệp và gửi hồ sơ..."
                  : "Đang gửi hồ sơ..."}
              </>
            ) : (
              <>
                <span className="material-symbols-outlined text-[18px]">send</span>
                Gửi hồ sơ
              </>
            )}
          </Button>
        </div>
      </form>
    </FormProvider>
  )
}
