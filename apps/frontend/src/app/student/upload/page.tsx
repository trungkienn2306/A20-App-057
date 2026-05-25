"use client"

import Link from "next/link"
import { useState } from "react"

import { DocumentUploadForm } from "@/components/student/DocumentUploadForm"
import { Button } from "@/components/ui/button"

export default function UploadPage() {
  const [documentTypeId, setDocumentTypeId] = useState("")
  const currentStep = documentTypeId ? 1 : 0

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
      <section className="rounded-[1.75rem] border border-white/70 bg-white/84 p-5 shadow-[0_22px_60px_-42px_rgba(23,28,33,0.26)] backdrop-blur-xl sm:p-6">
        <div className="mb-5 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full bg-primary/8 px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.22em] text-primary/75">
              <span className="material-symbols-outlined text-[16px]">upload_file</span>
              nộp hồ sơ
            </div>
            <h1 className="font-headline text-3xl font-black tracking-[-0.04em] text-on-surface sm:text-4xl">
              Nộp đơn mới
            </h1>
            <p className="max-w-2xl text-sm text-on-surface-variant sm:text-[15px]">
              Chọn loại đơn, điền biểu mẫu và gửi trong một lần.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {[
              { step: "1", label: "Chọn loại đơn" },
              { step: "2", label: "Điền biểu mẫu" },
              { step: "3", label: "Gửi hồ sơ" },
            ].map((item, index) => (
              <div
                key={item.step}
                className={`inline-flex items-center gap-2 rounded-full px-3.5 py-2 text-sm font-medium ${
                  index === currentStep
                    ? "bg-primary text-on-primary"
                    : "bg-surface-container-low text-on-surface-variant"
                }`}
              >
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-white/15 text-xs font-semibold">
                  {item.step}
                </span>
                {item.label}
              </div>
            ))}
          </div>
        </div>

        <DocumentUploadForm onDocumentTypeChange={setDocumentTypeId} />
      </section>

      <aside className="space-y-4 xl:sticky xl:top-28 xl:self-start">
        <section className="rounded-[1.5rem] border border-primary/15 bg-[linear-gradient(180deg,rgba(0,54,105,0.08),rgba(255,255,255,0.92))] p-5 shadow-[0_18px_46px_-36px_rgba(0,54,105,0.35)] backdrop-blur-xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-primary/70">
            trợ lý AI
          </p>
          <h2 className="mt-3 font-headline text-xl font-bold tracking-[-0.03em] text-on-surface">
            Cần hỏi nhanh trước khi nộp?
          </h2>
          <p className="mt-2 text-sm leading-6 text-on-surface-variant">
            Mở trợ lý để hỏi tình trạng hồ sơ hoặc yêu cầu hệ thống hiển thị đúng biểu mẫu ngay trong cuộc trò chuyện.
          </p>
          <Button asChild className="mt-4 w-full">
            <Link href="/student/chatbot">
              <span className="material-symbols-outlined text-[18px]">support_agent</span>
              Mở trợ lý AI
            </Link>
          </Button>
        </section>

        <section className="rounded-[1.5rem] border border-white/70 bg-white/84 p-5 shadow-[0_18px_46px_-36px_rgba(23,28,33,0.26)] backdrop-blur-xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-primary/70">
            tệp hỗ trợ
          </p>
          <div className="mt-4 space-y-3">
            {[
              { icon: "attach_file", label: "PDF, JPG, PNG" },
              { icon: "photo_size_select_small", label: "Dung lượng tối đa 10 MB" },
              { icon: "visibility", label: "Ưu tiên bản scan rõ nét" },
            ].map((item) => (
              <div key={item.label} className="flex items-center gap-3 rounded-2xl bg-surface-container-low px-4 py-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-white text-primary">
                  <span className="material-symbols-outlined text-[18px]">{item.icon}</span>
                </div>
                <p className="text-sm font-medium text-on-surface">{item.label}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-[1.5rem] border border-white/70 bg-white/84 p-5 shadow-[0_18px_46px_-36px_rgba(23,28,33,0.26)] backdrop-blur-xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-primary/70">
            thời gian tham chiếu
          </p>
          <div className="mt-4 space-y-3">
            {[
              { label: "AI kiểm tra", value: "vài phút" },
              { label: "Duyệt thủ công", value: "1-3 ngày" },
              { label: "Hồ sơ nhiều bước", value: "3-7 ngày" },
            ].map((item) => (
              <div key={item.label} className="flex items-center justify-between rounded-2xl bg-surface-container-low px-4 py-3">
                <span className="text-sm text-on-surface-variant">{item.label}</span>
                <span className="text-sm font-semibold text-on-surface">{item.value}</span>
              </div>
            ))}
          </div>
        </section>
      </aside>
    </div>
  )
}
