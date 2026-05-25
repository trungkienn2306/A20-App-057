import { useEffect, useMemo, useState } from "react"
import { Button } from "@/components/ui/button"
import { fetchDocumentTypes } from "@/services/documentTypes"
import type { DocumentTypeRead } from "@/types"

interface DocumentTypePickerCardProps {
  disabled?: boolean
  onSelect: (documentType: DocumentTypeRead) => void
  onCancel: () => void
}

export function DocumentTypePickerCard({
  disabled,
  onSelect,
  onCancel,
}: DocumentTypePickerCardProps) {
  const [documentTypes, setDocumentTypes] = useState<DocumentTypeRead[]>([])
  const [query, setQuery] = useState("")
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let mounted = true
    void (async () => {
      setIsLoading(true)
      setError(null)
      try {
        const data = await fetchDocumentTypes()
        if (!mounted) return
        setDocumentTypes(data)
      } catch (err) {
        if (!mounted) return
        setError(err instanceof Error ? err.message : "Không thể tải danh sách loại đơn.")
      } finally {
        if (mounted) setIsLoading(false)
      }
    })()

    return () => {
      mounted = false
    }
  }, [])

  const filteredDocumentTypes = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    if (!normalized) return documentTypes
    return documentTypes.filter((item) => item.name.toLowerCase().includes(normalized))
  }, [documentTypes, query])

  return (
    <div className="mt-3 space-y-4 rounded-[1.25rem] bg-surface-container-lowest/92 p-4 shadow-[0_18px_48px_-42px_rgba(0,54,105,0.58)] ring-1 ring-white/90">
      <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-start">
        <div className="space-y-1">
          <h3 className="text-sm font-semibold tracking-[-0.01em] text-on-surface">Chọn loại đơn để bắt đầu</h3>
          <p className="max-w-[54ch] text-xs leading-5 text-on-surface-variant">
            Chọn đúng loại đơn để mở biểu mẫu tương ứng.
          </p>
        </div>
        <span className="hidden rounded-xl bg-primary/10 px-3 py-2 text-xs font-semibold text-primary sm:inline-flex">
          {documentTypes.length} loại đơn
        </span>
      </div>

      <label className="relative block">
        <span className="sr-only">Tìm theo tên loại đơn</span>
        <span className="material-symbols-outlined pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[18px] text-on-surface-variant/70">
          search
        </span>
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Tìm theo tên loại đơn"
          className="h-11 w-full rounded-2xl border border-outline-variant/40 bg-white px-10 text-sm text-on-surface outline-none transition-all duration-300 placeholder:text-on-surface-variant/55 focus:border-primary/35 focus:shadow-[0_0_0_4px_rgba(0,54,105,0.08)]"
          disabled={disabled || isLoading}
        />
      </label>

      {isLoading ? (
        <div className="space-y-2" aria-label="Đang tải loại đơn">
          {["w-11/12", "w-full", "w-4/5"].map((width) => (
            <div key={width} className={`h-16 ${width} animate-pulse rounded-2xl bg-surface-container`} />
          ))}
        </div>
      ) : null}

      {error ? <p className="rounded-xl bg-error-container/70 px-3 py-2 text-xs text-on-error-container">{error}</p> : null}

      {!isLoading && !error && filteredDocumentTypes.length === 0 ? (
        <p className="rounded-xl bg-surface-container px-3 py-3 text-xs text-on-surface-variant">
          Không tìm thấy loại đơn phù hợp.
        </p>
      ) : null}

      <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
        {filteredDocumentTypes.map((item) => {
          const totalFields = item.form_schema?.fields?.length ?? 0
          const requiredFields =
            item.form_schema?.fields?.filter((field) => field.required).length ?? 0

          return (
            <button
              type="button"
              key={item.id}
              className="group w-full rounded-2xl bg-surface-container/78 p-3 text-left ring-1 ring-outline-variant/35 transition-all duration-300 hover:-translate-y-0.5 hover:bg-white hover:shadow-[0_18px_44px_-36px_rgba(0,54,105,0.55)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/45 active:translate-y-0 disabled:pointer-events-none disabled:opacity-60"
              onClick={() => onSelect(item)}
              disabled={disabled}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-on-surface">{item.name}</p>
                  <p className="mt-1 text-xs text-on-surface-variant">Thời gian xử lý: {item.sla_hours} giờ</p>
                </div>
                <span className="material-symbols-outlined text-[18px] text-primary opacity-0 transition-opacity duration-300 group-hover:opacity-100">
                  arrow_forward
                </span>
              </div>
              <p className="mt-2 inline-flex rounded-lg bg-white/70 px-2 py-1 text-xs text-on-surface-variant">
                Trường bắt buộc: {requiredFields}/{totalFields}
              </p>
            </button>
          )
        })}
      </div>

      <div className="flex justify-end">
        <Button type="button" variant="outline" onClick={onCancel} disabled={disabled}>
          Hủy
        </Button>
      </div>
    </div>
  )
}
