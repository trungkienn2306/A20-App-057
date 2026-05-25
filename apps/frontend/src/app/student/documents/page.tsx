"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import Link from "next/link"

import { DocumentList } from "@/components/student/DocumentList"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import { fetchMyDocuments } from "@/services/documents"
import type { DocumentListItem } from "@/services/documents"

type FilterStatus = "all" | "processing" | "approved" | "needs_update"

const FILTER_CHIPS: { label: string; value: FilterStatus }[] = [
  { label: "Tất cả", value: "all" },
  { label: "Đang xử lý", value: "processing" },
  { label: "Đã duyệt", value: "approved" },
  { label: "Cần bổ sung", value: "needs_update" },
]

const PROCESSING_STATUSES = [
  "PENDING_AI",
  "PENDING_REVIEW_MANUAL",
  "PROCESSING",
  "SUBMITTED",
]

function isRoutedStepStatus(status: string): boolean {
  return status.startsWith("ROUTED_STEP_")
}

export default function StudentDocumentsPage() {
  const [documents, setDocuments] = useState<DocumentListItem[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState("")
  const [activeFilter, setActiveFilter] = useState<FilterStatus>("all")

  const loadDocuments = useCallback(async () => {
    try {
      setIsLoading(true)
      setError(null)
      const data = await fetchMyDocuments()
      setDocuments(data.items)
    } catch {
      setError("Không thể tải danh sách hồ sơ. Vui lòng thử lại.")
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    loadDocuments()
  }, [loadDocuments])

  const totalDocs = documents.length
  const approvedCount = documents.filter((doc) => doc.status === "APPROVED_FINAL").length
  const pendingCount = documents.filter(
    (doc) => PROCESSING_STATUSES.includes(doc.status) || isRoutedStepStatus(doc.status),
  ).length
  const needsUpdateCount = documents.filter((doc) => doc.status === "NEEDS_UPDATE").length

  const filteredDocuments = useMemo(() => {
    return documents.filter((doc) => {
      const matchesSearch =
        searchQuery === "" ||
        doc.document_type_name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        doc.file_name.toLowerCase().includes(searchQuery.toLowerCase())

      const matchesFilter =
        activeFilter === "all" ||
        (activeFilter === "approved" && doc.status === "APPROVED_FINAL") ||
        (activeFilter === "needs_update" && doc.status === "NEEDS_UPDATE") ||
        (activeFilter === "processing" &&
          (PROCESSING_STATUSES.includes(doc.status) || isRoutedStepStatus(doc.status)))

      return matchesSearch && matchesFilter
    })
  }, [activeFilter, documents, searchQuery])

  const hasFilterApplied = searchQuery.trim().length > 0 || activeFilter !== "all"
  const emptyState = !isLoading && !error && totalDocs === 0
  const filteredEmpty = !isLoading && !error && totalDocs > 0 && filteredDocuments.length === 0

  return (
    <div className="space-y-5">
      <section className="rounded-xl bg-surface-container-lowest px-5 py-5 shadow-ambient sm:px-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full bg-primary/8 px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.22em] text-primary/75">
              <span className="material-symbols-outlined text-[16px]">folder_managed</span>
              hồ sơ sinh viên
            </div>
            <h1 className="font-headline text-3xl font-black tracking-[-0.04em] text-on-surface sm:text-4xl">
              Hồ sơ của tôi
            </h1>
            <p className="max-w-2xl text-sm text-on-surface-variant sm:text-[15px]">
              Tìm nhanh, xem trạng thái và mở chi tiết từng hồ sơ.
            </p>
          </div>

          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row">
            <Button asChild variant="outline" className="w-full sm:w-auto">
              <Link href="/student/chatbot">
                <span className="material-symbols-outlined text-[18px]">support_agent</span>
                Trợ lý AI
              </Link>
            </Button>
            <Button asChild className="w-full sm:w-auto">
              <Link href="/student/upload">
                <span className="material-symbols-outlined text-[18px]">add</span>
                Nộp đơn mới
              </Link>
            </Button>
          </div>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-3 xl:grid-cols-4">
          {[
            { label: "Tổng", value: totalDocs, icon: "description" },
            { label: "Đang xử lý", value: pendingCount, icon: "pending_actions" },
            { label: "Đã duyệt", value: approvedCount, icon: "task_alt" },
            { label: "Cần bổ sung", value: needsUpdateCount, icon: "warning" },
          ].map((item) => (
            <article
              key={item.label}
              className="flex items-center justify-between rounded-[1.25rem] border border-outline-variant/15 bg-surface-container-low px-4 py-4"
            >
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-on-surface-variant/70">
                  {item.label}
                </p>
                <p className="mt-2 text-3xl font-semibold tracking-[-0.04em] text-on-surface">
                  {item.value}
                </p>
              </div>
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-surface-container text-primary">
                <span className="material-symbols-outlined text-[20px]">{item.icon}</span>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="rounded-xl bg-surface-container-lowest p-5 shadow-ambient sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="font-headline text-2xl font-bold tracking-[-0.03em] text-on-surface">
              Danh sách hồ sơ
            </h2>
            <p className="mt-1 text-sm text-on-surface-variant">
              {isLoading
                ? "Đang tải dữ liệu"
                : `${filteredDocuments.length} kết quả đang hiển thị`}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" onClick={loadDocuments} disabled={isLoading}>
              <span className="material-symbols-outlined text-[18px]">refresh</span>
              Tải lại
            </Button>
            {hasFilterApplied && (
              <Button
                variant="secondary"
                onClick={() => {
                  setSearchQuery("")
                  setActiveFilter("all")
                }}
              >
                <span className="material-symbols-outlined text-[18px]">filter_alt_off</span>
                Xóa lọc
              </Button>
            )}
          </div>
        </div>

        <div className="mt-5 space-y-3">
          <label className="relative block">
            <span className="sr-only">Tìm kiếm hồ sơ</span>
            <span className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-on-surface-variant/55">
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">search</span>
            </span>
            <input
              type="text"
              placeholder="Tìm theo loại đơn hoặc tên tệp"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              className="h-12 w-full rounded-2xl border border-outline-variant/45 bg-surface-container-lowest pl-12 pr-4 text-sm text-on-surface outline-none transition-all duration-200 placeholder:text-on-surface-variant/55 focus:border-primary/35 focus:bg-white focus:shadow-[0_0_0_4px_rgba(0,54,105,0.08)]"
            />
          </label>

          <div className="flex flex-wrap gap-2" role="group" aria-label="Lọc theo trạng thái">
            {FILTER_CHIPS.map((chip) => (
              <button
                key={chip.value}
                onClick={() => setActiveFilter(chip.value)}
                aria-pressed={activeFilter === chip.value}
                className={cn(
                  "rounded-full border px-4 py-2 text-sm font-medium transition-all duration-200",
                  activeFilter === chip.value
                    ? "border-primary bg-primary text-on-primary shadow-[0_14px_28px_-24px_rgba(0,54,105,0.72)]"
                    : "border-outline-variant/35 bg-surface-container-low text-on-surface-variant hover:border-primary/25 hover:text-on-surface",
                )}
              >
                {chip.label}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-6">
          {filteredEmpty ? (
            <div className="rounded-[1.5rem] border border-dashed border-outline-variant/35 bg-surface-container-low px-6 py-10 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-3xl bg-primary/10 text-primary">
                <span className="material-symbols-outlined text-[22px]">manage_search</span>
              </div>
              <h3 className="mt-4 font-headline text-xl font-bold tracking-[-0.03em] text-on-surface">
                Không có kết quả phù hợp
              </h3>
              <div className="mt-5 flex justify-center">
                <Button
                  variant="outline"
                  onClick={() => {
                    setSearchQuery("")
                    setActiveFilter("all")
                  }}
                >
                  Đặt lại bộ lọc
                </Button>
              </div>
            </div>
          ) : emptyState ? (
            <div className="rounded-[1.5rem] border border-dashed border-outline-variant/35 bg-surface-container-low px-6 py-10 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-3xl bg-primary/10 text-primary">
                <span className="material-symbols-outlined text-[22px]">folder_open</span>
              </div>
              <h3 className="mt-4 font-headline text-xl font-bold tracking-[-0.03em] text-on-surface">
                Chưa có hồ sơ nào
              </h3>
              <div className="mt-5 flex justify-center">
                <Button asChild>
                  <Link href="/student/upload">Bắt đầu nộp hồ sơ</Link>
                </Button>
              </div>
            </div>
          ) : (
            <DocumentList
              documents={filteredDocuments}
              isLoading={isLoading}
              error={error}
            />
          )}
        </div>
      </section>
    </div>
  )
}
