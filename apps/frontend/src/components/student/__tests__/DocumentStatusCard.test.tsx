import React from "react"
import { render, screen } from "@testing-library/react"
import { DocumentStatusCard } from "../DocumentStatusCard"
import type { DocumentListItem } from "@/services/documents"

const mockDoc: DocumentListItem = {
  id: "1",
  doc_type_id: "1",
  document_type_name: "Don xin chung nhan sinh vien",
  status: "PENDING_AI",
  created_at: "2026-04-01T10:00:00Z",
  updated_at: "2026-04-01T10:00:00Z",
  file_name: "don_xin.pdf",
}

describe("DocumentStatusCard", () => {
  it("renders document type name", () => {
    render(<DocumentStatusCard document={mockDoc} />)
    expect(screen.getByText("Don xin chung nhan sinh vien")).toBeInTheDocument()
  })

  it("renders status badge for PENDING_AI", () => {
    render(<DocumentStatusCard document={mockDoc} />)
    expect(screen.getByText(/dang xu ly ai/i)).toBeInTheDocument()
  })

  it("renders PROCESSING status correctly", () => {
    render(<DocumentStatusCard document={{ ...mockDoc, status: "PROCESSING" }} />)
    expect(screen.getByText(/dang xu ly/i)).toBeInTheDocument()
  })

  it("renders APPROVED_FINAL status correctly", () => {
    render(
      <DocumentStatusCard document={{ ...mockDoc, status: "APPROVED_FINAL" }} />,
    )
    expect(screen.getByText(/da duyet/i)).toBeInTheDocument()
  })

  it("renders file name", () => {
    render(<DocumentStatusCard document={mockDoc} />)
    expect(screen.getByText(/don_xin\.pdf/)).toBeInTheDocument()
  })

  it("renders link to document detail page", () => {
    render(<DocumentStatusCard document={mockDoc} />)
    const link = screen.getByRole("link")
    expect(link).toHaveAttribute("href", "/student/documents/1")
  })
})
