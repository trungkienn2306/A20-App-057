import { act, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { RouteTransitionIndicator } from "../RouteTransitionIndicator"

const mockUsePathname = vi.fn<() => string | null>(() => "/student/documents")
const mockUseSearchParams = vi.fn<() => URLSearchParams>(() => new URLSearchParams())

vi.mock("next/navigation", () => ({
  usePathname: () => mockUsePathname(),
  useSearchParams: () => mockUseSearchParams(),
}))

describe("RouteTransitionIndicator", () => {
  beforeEach(() => {
    vi.useFakeTimers()
    mockUsePathname.mockReturnValue("/student/documents")
    mockUseSearchParams.mockReturnValue(new URLSearchParams())
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it("shows progress feedback for browser history navigation", () => {
    render(<RouteTransitionIndicator />)

    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate"))
    })

    expect(screen.getByLabelText("Đang chuyển trang")).toBeInTheDocument()
  })

  it("quickly hides progress feedback for canceled route clicks", () => {
    render(
      <>
        <RouteTransitionIndicator />
        <a href="/student/upload" onClick={(event) => event.preventDefault()}>
          Nộp đơn mới
        </a>
      </>,
    )

    act(() => {
      fireEvent.click(screen.getByRole("link", { name: /Nộp đơn mới/i }))
    })
    expect(screen.getByLabelText("Đang chuyển trang")).toBeInTheDocument()

    act(() => {
      vi.advanceTimersByTime(300)
    })

    expect(screen.queryByLabelText("Đang chuyển trang")).not.toBeInTheDocument()
  })

  it("hides after query-only navigation changes", () => {
    const { rerender } = render(<RouteTransitionIndicator />)

    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate"))
    })
    mockUseSearchParams.mockReturnValue(new URLSearchParams("status=pending"))
    rerender(<RouteTransitionIndicator />)

    act(() => {
      vi.advanceTimersByTime(240)
    })

    expect(screen.queryByLabelText("Đang chuyển trang")).not.toBeInTheDocument()
  })

  it("hides after the pathname changes", () => {
    const { rerender } = render(<RouteTransitionIndicator />)

    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate"))
    })
    mockUsePathname.mockReturnValue("/student/upload")
    rerender(<RouteTransitionIndicator />)

    act(() => {
      vi.advanceTimersByTime(240)
    })

    expect(screen.queryByLabelText("Đang chuyển trang")).not.toBeInTheDocument()
  })
})
