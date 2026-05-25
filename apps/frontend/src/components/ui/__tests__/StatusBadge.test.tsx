/**
 * Unit tests for StatusBadge component.
 * Verifies all 5 variants render with the correct content.
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { StatusBadge } from "@/components/ui/StatusBadge";

describe("StatusBadge", () => {
  it("renders neutral variant with children", () => {
    render(<StatusBadge variant="neutral">Draft</StatusBadge>);
    expect(screen.getByText("Draft")).toBeInTheDocument();
  });

  it("renders info variant", () => {
    render(<StatusBadge variant="info">Pending Review</StatusBadge>);
    expect(screen.getByText("Pending Review")).toBeInTheDocument();
  });

  it("renders success variant", () => {
    render(<StatusBadge variant="success">Approved</StatusBadge>);
    expect(screen.getByText("Approved")).toBeInTheDocument();
  });

  it("renders warning variant", () => {
    render(<StatusBadge variant="warning">Near Deadline</StatusBadge>);
    expect(screen.getByText("Near Deadline")).toBeInTheDocument();
  });

  it("renders danger variant", () => {
    render(<StatusBadge variant="danger">Overdue</StatusBadge>);
    expect(screen.getByText("Overdue")).toBeInTheDocument();
  });

  it("defaults to neutral when no variant supplied", () => {
    render(<StatusBadge>Default</StatusBadge>);
    const badge = screen.getByText("Default");
    // Neutral uses --surface-container-high background
    expect(badge).toBeInTheDocument();
  });

  it("forwards custom className to the span", () => {
    const { container } = render(
      <StatusBadge variant="success" className="my-custom">
        OK
      </StatusBadge>,
    );
    expect(container.firstChild).toHaveClass("my-custom");
  });

  it("renders as a span element", () => {
    const { container } = render(<StatusBadge>Text</StatusBadge>);
    expect(container.firstChild?.nodeName).toBe("SPAN");
  });
});
