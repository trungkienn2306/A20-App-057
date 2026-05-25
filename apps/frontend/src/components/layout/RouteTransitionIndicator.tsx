"use client"

import { useEffect, useRef, useState } from "react"
import { usePathname, useSearchParams } from "next/navigation"

const COMPLETE_DELAY_MS = 240
const CANCELED_CLICK_HIDE_DELAY_MS = 300
const FALLBACK_HIDE_DELAY_MS = 1600

function isInternalRouteClick(event: MouseEvent): boolean {
  if (event.defaultPrevented || event.button !== 0) return false
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false

  const target = event.target instanceof Element ? event.target.closest("a[href]") : null
  if (!(target instanceof HTMLAnchorElement)) return false
  if (target.target && target.target !== "_self") return false
  if (target.hasAttribute("download")) return false

  const url = new URL(target.href)
  if (url.origin !== window.location.origin) return false

  const current = `${window.location.pathname}${window.location.search}`
  const next = `${url.pathname}${url.search}`
  return current !== next
}

export function RouteTransitionIndicator() {
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const routeKey = `${pathname}?${searchParams.toString()}`
  const [status, setStatus] = useState<"idle" | "loading" | "finishing">("idle")
  const previousRouteKey = useRef(routeKey)
  const canceledClickTimer = useRef<number | null>(null)

  useEffect(() => {
    const clearCanceledClickTimer = () => {
      if (canceledClickTimer.current === null) return
      window.clearTimeout(canceledClickTimer.current)
      canceledClickTimer.current = null
    }

    const show = () => {
      clearCanceledClickTimer()
      setStatus("loading")
    }

    const handleClick = (event: MouseEvent) => {
      if (!isInternalRouteClick(event)) return

      const startingPath = `${window.location.pathname}${window.location.search}`
      show()

      canceledClickTimer.current = window.setTimeout(() => {
        canceledClickTimer.current = null
        const currentPath = `${window.location.pathname}${window.location.search}`
        if (event.defaultPrevented && currentPath === startingPath) {
          setStatus("idle")
        }
      }, CANCELED_CLICK_HIDE_DELAY_MS)
    }

    window.addEventListener("popstate", show)
    document.addEventListener("click", handleClick, true)

    return () => {
      clearCanceledClickTimer()
      window.removeEventListener("popstate", show)
      document.removeEventListener("click", handleClick, true)
    }
  }, [])

  useEffect(() => {
    if (previousRouteKey.current === routeKey) return

    previousRouteKey.current = routeKey
    setStatus("finishing")

    const timer = window.setTimeout(() => {
      setStatus("idle")
    }, COMPLETE_DELAY_MS)

    return () => window.clearTimeout(timer)
  }, [routeKey])

  useEffect(() => {
    if (status !== "loading") return

    const timer = window.setTimeout(() => {
      setStatus("idle")
    }, FALLBACK_HIDE_DELAY_MS)

    return () => window.clearTimeout(timer)
  }, [status])

  if (status === "idle") return null

  return (
    <div className="pointer-events-none fixed inset-x-0 top-0 z-[100] h-1 overflow-hidden bg-primary/10" aria-live="polite" aria-label="Đang chuyển trang">
      <div
        className={
          status === "finishing"
            ? "h-full w-full bg-[linear-gradient(90deg,#003669,#3f7fbd)] transition-all duration-200 ease-out"
            : "h-full w-2/3 origin-left animate-[route-progress_1.2s_ease-in-out_infinite] bg-[linear-gradient(90deg,#003669,#3f7fbd,#a6c8ff)]"
        }
      />
    </div>
  )
}
