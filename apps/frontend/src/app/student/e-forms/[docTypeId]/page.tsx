"use client"

import { useMemo, useState } from "react"
import { useParams, useRouter, useSearchParams } from "next/navigation"
import { useMutation, useQuery } from "@tanstack/react-query"
import { FormProvider, useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import toast from "react-hot-toast"
import { AlertTriangle, ArrowLeft, Loader2, Send } from "lucide-react"

import { FieldRenderer } from "@/components/forms/FieldRenderer"
import {
  StudentHero,
  StudentInfoPanel,
  StudentProgressSteps,
} from "@/components/student/StudentPagePrimitives"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api-client"
import { normalizeFieldsFromDocType, buildZodSchema } from "@/lib/form-schema"
import { submitEForm } from "@/services/documents"
import { fetchDocumentTypeById } from "@/services/documentTypes"

export default function EFormPage() {
  const { docTypeId } = useParams<{ docTypeId: string }>()
  const router = useRouter()
  const searchParams = useSearchParams()
  const resubmitDocId = searchParams.get("resubmit") ?? undefined
  const [isSubmittingWithFile, setIsSubmittingWithFile] = useState(false)

  const {
    data: docType,
    isLoading,
    error: loadError,
  } = useQuery({
    queryKey: ["document-type", docTypeId],
    queryFn: () => fetchDocumentTypeById(docTypeId),
    staleTime: 0,
    refetchOnMount: "always",
  })

  const fields = useMemo(
    () => (docType ? normalizeFieldsFromDocType(docType) : []),
    [docType],
  )
  const schema = useMemo(() => buildZodSchema(fields), [fields])

  const methods = useForm({
    resolver: zodResolver(schema),
    mode: "onSubmit",
  })

  const submitMut = useMutation({
    mutationFn: (formData: Record<string, unknown>) =>
      submitEForm({
        doc_type_id: docTypeId,
        values: formData,
        fields,
      }),
    onSuccess: () => {
      setIsSubmittingWithFile(false)
      toast.success(resubmitDocId ? "Nộp bổ sung thành công." : "Nộp đơn thành công.")
      router.push("/student/documents")
    },
    onError: (error) => {
      setIsSubmittingWithFile(false)
      toast.error(
        error instanceof ApiError ? error.message : "Có lỗi xảy ra khi nộp đơn.",
      )
    },
  })

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="rounded-[1.75rem] border border-white/70 bg-white/84 p-6 shadow-[0_24px_64px_-42px_rgba(23,28,33,0.28)]">
          <Skeleton className="h-5 w-28" />
          <Skeleton className="mt-4 h-10 w-2/3" />
          <Skeleton className="mt-3 h-5 w-1/2" />
          <div className="mt-6 grid gap-3 sm:grid-cols-3">
            {[0, 1, 2].map((item) => (
              <Skeleton key={item} className="h-20 rounded-[1.25rem]" />
            ))}
          </div>
        </div>

        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
          <div className="rounded-[1.75rem] border border-white/70 bg-white/84 p-6 shadow-[0_24px_64px_-42px_rgba(23,28,33,0.28)]">
            {[0, 1, 2, 3].map((item) => (
              <div key={item} className="mb-5 space-y-2 last:mb-0">
                <Skeleton className="h-4 w-40" />
                <Skeleton className="h-11 w-full rounded-2xl" />
              </div>
            ))}
          </div>
          <div className="space-y-4">
            <Skeleton className="h-56 rounded-[1.5rem]" />
            <Skeleton className="h-56 rounded-[1.5rem]" />
          </div>
        </div>
      </div>
    )
  }

  if (loadError || !docType) {
    return (
      <div className="rounded-[1.75rem] border border-rose-200 bg-white/88 px-6 py-16 text-center shadow-[0_24px_64px_-42px_rgba(23,28,33,0.28)]">
        <AlertTriangle className="mx-auto text-error" size={52} />
        <h1 className="mt-4 font-headline text-2xl font-bold tracking-[-0.03em] text-on-surface">
          Không thể tải thông tin biểu mẫu
        </h1>
        <p className="mx-auto mt-2 max-w-xl text-sm leading-7 text-on-surface-variant">
          Biểu mẫu này hiện không sẵn sàng hoặc đường dẫn không hợp lệ. Quay lại danh sách để chọn lại loại đơn cần nộp.
        </p>
        <div className="mt-5 flex justify-center">
          <Button variant="outline" onClick={() => router.back()}>
            Quay lại
          </Button>
        </div>
      </div>
    )
  }

  if (fields.length === 0) {
    return (
      <div className="rounded-[1.75rem] border border-amber-200 bg-white/88 px-6 py-16 text-center shadow-[0_24px_64px_-42px_rgba(23,28,33,0.28)]">
        <AlertTriangle className="mx-auto text-amber-600" size={52} />
        <h1 className="mt-4 font-headline text-2xl font-bold tracking-[-0.03em] text-on-surface">
          Biểu mẫu chưa được cấu hình
        </h1>
        <p className="mx-auto mt-2 max-w-xl text-sm leading-7 text-on-surface-variant">
          Loại đơn này chưa có trường dữ liệu để sinh viên điền. Bạn cần liên hệ quản trị viên hoặc quay lại chọn một loại đơn khác.
        </p>
        <div className="mt-5 flex justify-center">
          <Button variant="outline" onClick={() => router.back()}>
            Quay lại
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <button
        onClick={() => router.back()}
        className="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-2 text-sm text-on-surface-variant shadow-[0_12px_28px_-24px_rgba(23,28,33,0.45)] transition-colors duration-200 hover:text-primary"
      >
        <ArrowLeft size={16} />
        Quay lại
      </button>

      <StudentHero
        eyebrow={resubmitDocId ? "nộp bổ sung" : "biểu mẫu điện tử"}
        icon={resubmitDocId ? "published_with_changes" : "description"}
        title={docType.name}
        description={
          resubmitDocId
            ? "Bạn đang đi qua luồng bổ sung hồ sơ. Hãy chỉnh lại đúng phần được yêu cầu rồi gửi lại để tiếp tục quy trình."
            : "Điền đầy đủ biểu mẫu theo yêu cầu của loại đơn này. Dữ liệu sẽ được gửi trong cùng một giao dịch với tệp đính kèm nếu quy trình có yêu cầu."
        }
        stats={[
          {
            label: "số trường",
            value: String(fields.length),
            hint: "Tự động sinh theo cấu hình hiện tại",
          },
          {
            label: "Thời gian xử lý tham chiếu",
            value: `${docType.sla_hours} giờ`,
            hint: "Thời gian có thể thay đổi theo mức độ phức tạp",
          },
          {
            label: "bước nội bộ",
            value: String(docType.workflow_steps.length),
            hint: "Số bước xử lý sau khi bạn gửi hồ sơ",
          },
        ]}
        aside={
          <div className="space-y-4">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-primary/70">
                giai đoạn hiện tại
              </p>
              <p className="mt-2 font-headline text-xl font-bold tracking-[-0.03em] text-on-surface">
                Điền biểu mẫu và gửi một lần
              </p>
            </div>
            <StudentProgressSteps
              currentStep={2}
              steps={["Chọn loại đơn", "Điền biểu mẫu", "Gửi xác nhận"]}
              className="border-none bg-transparent p-0 shadow-none"
            />
          </div>
        }
      />

      {resubmitDocId && (
        <div className="rounded-[1.5rem] border border-amber-200 bg-amber-50/90 px-5 py-4">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 text-amber-600" size={18} />
            <div>
              <p className="text-sm font-semibold text-amber-900">
                Đây là lần nộp bổ sung
              </p>
              <p className="mt-1 text-sm leading-7 text-amber-800">
                Kiểm tra kỹ các trường liên quan tới phản hồi trước đó rồi gửi lại để hồ sơ tiếp tục được xử lý.
              </p>
            </div>
          </div>
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <section className="rounded-[1.75rem] border border-white/70 bg-white/84 p-5 shadow-[0_24px_64px_-42px_rgba(23,28,33,0.28)] backdrop-blur-xl sm:p-6">
          <div className="mb-5 space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-primary/70">
              nội dung biểu mẫu
            </p>
            <h2 className="font-headline text-2xl font-bold tracking-[-0.03em] text-on-surface">
              Hoàn tất thông tin trước khi gửi
            </h2>
          </div>

          <FormProvider {...methods}>
            <form
              onSubmit={methods.handleSubmit((data) => {
                const hasFileUpload = fields.some((field) => {
                  if (field.type !== "FILE_UPLOAD") {
                    return false
                  }
                  const value = data[field.id]
                  return (
                    value instanceof File ||
                    (typeof FileList !== "undefined" &&
                      value instanceof FileList &&
                      value.length > 0)
                  )
                })
                setIsSubmittingWithFile(hasFileUpload)
                submitMut.mutate(data as Record<string, unknown>)
              })}
              noValidate
              className="space-y-5"
            >
              {fields.map((field) => (
                <FieldRenderer key={field.id} field={field} />
              ))}

              <div className="flex flex-col gap-3 rounded-[1.5rem] border border-white/70 bg-[linear-gradient(180deg,rgba(0,54,105,0.05),rgba(255,255,255,0.78))] p-4 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <p className="text-sm font-semibold text-on-surface">
                    Gửi hồ sơ sau khi kiểm tra lại dữ liệu
                  </p>
                  <p className="text-sm leading-7 text-on-surface-variant">
                    Sau khi gửi, bạn có thể theo dõi trạng thái và lịch sử xử lý tại trang hồ sơ của tôi.
                  </p>
                </div>

                <Button
                  type="submit"
                  className="w-full gap-2 sm:w-auto"
                  disabled={submitMut.isPending}
                >
                  {submitMut.isPending ? (
                    <>
                      <Loader2 size={16} className="animate-spin" />
                      {isSubmittingWithFile
                        ? "Đang tải tệp và gửi..."
                        : "Đang gửi..."}
                    </>
                  ) : (
                    <>
                      <Send size={16} />
                      {resubmitDocId ? "Nộp bổ sung" : "Nộp đơn"}
                    </>
                  )}
                </Button>
              </div>
            </form>
          </FormProvider>
        </section>

        <aside className="space-y-4 xl:sticky xl:top-28 xl:self-start">
          <StudentInfoPanel
            title="Những điểm cần kiểm tra"
            icon="rule_settings"
            items={[
              {
                icon: "check_circle",
                label: "Điền đủ tất cả trường bắt buộc trước khi gửi.",
              },
              {
                icon: "perm_media",
                label: "Nếu có tệp đính kèm, ưu tiên bản scan rõ nét và đủ trang.",
              },
              {
                icon: "history_toggle_off",
                label: "Thời gian xử lý tham chiếu cho loại đơn này",
                value: `${docType.sla_hours} giờ`,
              },
            ]}
          />

          <StudentInfoPanel
            title="Sau khi gửi"
            icon="forward"
            items={[
              {
                icon: "inventory_2",
                label: "Hồ sơ sẽ xuất hiện trong trang hồ sơ của tôi.",
              },
              {
                icon: "route",
                label: "Quy trình nội bộ dự kiến",
                value: `${docType.workflow_steps.length} bước`,
              },
              {
                icon: "notifications",
                label: "Bạn sẽ nhận phản hồi khi trạng thái có thay đổi.",
              },
            ]}
          />
        </aside>
      </div>
    </div>
  )
}
