/**
 * Unit tests for AuditLogEntry component.
 * Verifies actor name, action badge label, timestamp rendering,
 * optional comment, dateTime attribute on <time>, and minimal-props render.
 *
 * Props: actorName, action (ApprovalAction), timestamp (ISO string),
 *        comment? (string | null), isFirst?, className?
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { AuditLogEntry } from "@/components/ui/AuditLogEntry";
import type { ApprovalAction } from "@/types";

const BASE_PROPS = {
  actorName: "nguyen.van.a@university.edu",
  action: "APPROVED" as ApprovalAction,
  timestamp: "2024-03-15T10:30:00Z",
};

describe("AuditLogEntry", () => {
  it("renders actor name", () => {
    render(<AuditLogEntry {...BASE_PROPS} />);
    expect(
      screen.getByText("nguyen.van.a@university.edu"),
    ).toBeInTheDocument();
  });

  it("renders action label text via StatusBadge for APPROVED", () => {
    render(<AuditLogEntry {...BASE_PROPS} />);
    expect(screen.getByText("Đã duyệt")).toBeInTheDocument();
  });

  it("renders action label text for REJECTED", () => {
    render(
      <AuditLogEntry {...BASE_PROPS} action="REJECTED" />,
    );
    expect(screen.getByText("Từ chối")).toBeInTheDocument();
  });

  it("renders action label text for VERIFIED", () => {
    render(<AuditLogEntry {...BASE_PROPS} action="VERIFIED" />);
    expect(screen.getByText("Đã xác minh")).toBeInTheDocument();
  });

  it("renders action label text for REQUEST_REVISION", () => {
    render(<AuditLogEntry {...BASE_PROPS} action="REQUEST_REVISION" />);
    expect(screen.getByText("Yêu cầu chỉnh sửa")).toBeInTheDocument();
  });

  it("renders action label text for TRANSFERRED", () => {
    render(<AuditLogEntry {...BASE_PROPS} action="TRANSFERRED" />);
    expect(screen.getByText("Chuyển tiếp")).toBeInTheDocument();
  });

  it("renders the timestamp text", () => {
    render(<AuditLogEntry {...BASE_PROPS} />);
    expect(screen.getByText("2024-03-15T10:30:00Z")).toBeInTheDocument();
  });

  it("time element has correct dateTime attribute", () => {
    render(<AuditLogEntry {...BASE_PROPS} />);
    const timeEl = screen.getByText("2024-03-15T10:30:00Z").closest("time");
    expect(timeEl).toHaveAttribute("dateTime", "2024-03-15T10:30:00Z");
  });

  it("renders comment when provided", () => {
    render(
      <AuditLogEntry {...BASE_PROPS} comment="Please revise section 2" />,
    );
    expect(screen.getByText(/Please revise section 2/)).toBeInTheDocument();
  });

  it("does not render comment element when comment is omitted", () => {
    render(<AuditLogEntry {...BASE_PROPS} />);
    expect(screen.queryByText(/Please revise/)).not.toBeInTheDocument();
  });

  it("does not render comment element when comment is null", () => {
    render(<AuditLogEntry {...BASE_PROPS} comment={null} />);
    // No italicised paragraph should appear
    const { container } = render(<AuditLogEntry {...BASE_PROPS} comment={null} />);
    expect(container.querySelector("p.italic")).not.toBeInTheDocument();
  });

  it("renders without crash with minimal props", () => {
    render(<AuditLogEntry {...BASE_PROPS} />);
    expect(
      screen.getByText("nguyen.van.a@university.edu"),
    ).toBeInTheDocument();
  });

  it("renders without crash when isFirst=true", () => {
    render(<AuditLogEntry {...BASE_PROPS} isFirst={true} />);
    expect(
      screen.getByText("nguyen.van.a@university.edu"),
    ).toBeInTheDocument();
  });
});
