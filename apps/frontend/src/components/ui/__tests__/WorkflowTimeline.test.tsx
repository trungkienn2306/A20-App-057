/**
 * Unit tests for WorkflowTimeline component.
 * Verifies step labels, status rendering (completed/active/pending),
 * optional timestamp and description, and edge cases (0 or 1 step).
 *
 * Props: steps: Array<{ label, status, description?, timestamp? }>
 * Step status: "completed" | "active" | "pending"
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { WorkflowTimeline } from "@/components/ui/WorkflowTimeline";

const STEPS = [
  { label: "Submitted", status: "completed" as const, timestamp: "2024-01-01" },
  { label: "Under Review", status: "active" as const },
  { label: "Final Approval", status: "pending" as const },
];

describe("WorkflowTimeline", () => {
  it("renders all step labels", () => {
    render(<WorkflowTimeline steps={STEPS} />);
    expect(screen.getByText("Submitted")).toBeInTheDocument();
    expect(screen.getByText("Under Review")).toBeInTheDocument();
    expect(screen.getByText("Final Approval")).toBeInTheDocument();
  });

  it("completed step has aria-label indicating completed status", () => {
    render(<WorkflowTimeline steps={STEPS} />);
    const completedNode = screen.getByLabelText(/Submitted.*completed/);
    expect(completedNode).toBeInTheDocument();
  });

  it("active step has aria-label indicating active status", () => {
    render(<WorkflowTimeline steps={STEPS} />);
    const activeNode = screen.getByLabelText(/Under Review.*active/);
    expect(activeNode).toBeInTheDocument();
  });

  it("pending step has aria-label indicating pending status", () => {
    render(<WorkflowTimeline steps={STEPS} />);
    const pendingNode = screen.getByLabelText(/Final Approval.*pending/);
    expect(pendingNode).toBeInTheDocument();
  });

  it("renders timestamp when provided", () => {
    render(<WorkflowTimeline steps={STEPS} />);
    expect(screen.getByText("2024-01-01")).toBeInTheDocument();
  });

  it("does not render timestamp when omitted", () => {
    render(<WorkflowTimeline steps={STEPS} />);
    // "Under Review" and "Final Approval" have no timestamp
    // Only one timestamp should appear (from Submitted step)
    const timestamps = screen
      .getAllByText("2024-01-01")
      .filter((el) => el.tagName !== "BUTTON");
    expect(timestamps).toHaveLength(1);
  });

  it("renders description when provided", () => {
    const stepsWithDesc = [
      {
        label: "Step A",
        status: "completed" as const,
        description: "Initial submission received",
      },
    ];
    render(<WorkflowTimeline steps={stepsWithDesc} />);
    expect(
      screen.getByText("Initial submission received"),
    ).toBeInTheDocument();
  });

  it("does not render description when omitted", () => {
    render(<WorkflowTimeline steps={STEPS} />);
    expect(
      screen.queryByText("Initial submission received"),
    ).not.toBeInTheDocument();
  });

  it("renders without crash with 0 steps (empty array)", () => {
    const { container } = render(<WorkflowTimeline steps={[]} />);
    expect(container.firstChild).toBeInTheDocument();
  });

  it("renders correctly with 1 step", () => {
    const singleStep = [{ label: "Only Step", status: "active" as const }];
    render(<WorkflowTimeline steps={singleStep} />);
    expect(screen.getByText("Only Step")).toBeInTheDocument();
  });

  it("renders without vertical track when steps length is 1", () => {
    const singleStep = [{ label: "Solo", status: "active" as const }];
    const { container } = render(<WorkflowTimeline steps={singleStep} />);
    // Track is only rendered when steps.length > 1
    const track = container.querySelector("[aria-hidden='true']");
    expect(track).not.toBeInTheDocument();
  });
});
