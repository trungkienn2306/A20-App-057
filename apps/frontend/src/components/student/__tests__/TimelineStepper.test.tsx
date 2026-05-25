import React from "react"
import { render, screen } from "@testing-library/react"
import { TimelineStepper } from "../TimelineStepper"
import type { WorkflowProgress } from "@/services/documents"

const mockProgress: WorkflowProgress = {
  current_step: 2,
  total_steps: 4,
  current_dept_name: "Phong Cong tac sinh vien",
}

describe("TimelineStepper", () => {
  it("renders numbered steps", () => {
    render(<TimelineStepper progress={mockProgress} />)
    expect(screen.getByText("Buoc 1")).toBeInTheDocument()
    expect(screen.getByText("Buoc 2")).toBeInTheDocument()
    expect(screen.getByText("Buoc 3")).toBeInTheDocument()
    expect(screen.getByText("Buoc 4")).toBeInTheDocument()
  })

  it("shows step progress fraction", () => {
    render(<TimelineStepper progress={mockProgress} />)
    expect(screen.getByText(/2\s*\/\s*4/)).toBeInTheDocument()
  })

  it("shows current department name", () => {
    render(<TimelineStepper progress={mockProgress} />)
    expect(screen.getAllByText(/Phong Cong tac sinh vien/)).toHaveLength(2)
  })

  it("marks completed, in-progress, and pending steps", () => {
    render(<TimelineStepper progress={mockProgress} />)
    const items = screen.getAllByRole("listitem")
    expect(items[0]).toHaveAttribute("data-status", "completed")
    expect(items[1]).toHaveAttribute("data-status", "in_progress")
    expect(items[2]).toHaveAttribute("data-status", "pending")
  })
})
