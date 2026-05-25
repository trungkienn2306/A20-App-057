"use client"

import { DocumentStatusCard } from "./DocumentStatusCard"
import { Skeleton } from "@/components/ui/skeleton"
import type { DocumentListItem } from "@/services/documents"

interface DocumentListProps {
  documents: DocumentListItem[]
  isLoading?: boolean
  error?: string | null
}

function DocumentListSkeleton() {
  return (
    <div className="space-y-4">
      {[1, 2, 3].map((item) => (
        <div
          key={item}
          className="rounded-[1.5rem] border border-white/70 bg-white/75 p-5 shadow-[0_16px_42px_-34px_rgba(23,28,33,0.28)]"
        >
          <div className="flex items-start justify-between gap-4">
            <div className="flex flex-1 items-start gap-4">
              <Skeleton className="h-12 w-12 rounded-2xl bg-surface-container-highest" />
              <div className="flex-1 space-y-3">
                <Skeleton className="h-4 w-2/3" />
                <Skeleton className="h-3 w-1/2" />
                <Skeleton className="h-3 w-1/3" />
              </div>
            </div>
            <Skeleton className="h-7 w-28 rounded-full bg-surface-container-highest" />
          </div>
        </div>
      ))}
    </div>
  )
}

export function DocumentList({ documents, isLoading, error }: DocumentListProps) {
  if (isLoading) {
    return <DocumentListSkeleton />
  }

  if (error) {
    return (
      <div className="rounded-[1.5rem] border border-rose-200 bg-rose-50/80 px-6 py-12 text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-3xl bg-rose-100 text-rose-700">
          <span className="material-symbols-outlined text-[26px]">error</span>
        </div>
        <h3 className="mt-4 font-headline text-xl font-bold tracking-[-0.03em] text-on-surface">
          Không thể tải danh sách hồ sơ
        </h3>
        <p className="mt-2 text-sm leading-7 text-on-surface-variant">{error}</p>
      </div>
    )
  }

  if (documents.length === 0) {
    return (
      <div className="rounded-[1.5rem] border border-dashed border-outline-variant/40 bg-surface-container-low px-6 py-12 text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-3xl bg-primary/10 text-primary">
          <span className="material-symbols-outlined text-[26px]">inbox</span>
        </div>
        <p className="mt-4 font-headline text-xl font-bold tracking-[-0.03em] text-on-surface">
          Chưa có hồ sơ để hiển thị
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {documents.map((doc) => (
        <DocumentStatusCard key={doc.id} document={doc} />
      ))}
    </div>
  )
}
