/**
 * Unit tests for BentoMetricCard component.
 * Verifies label, value, optional unit/trend, wide layout class,
 * decorative orb aria-hidden, and all accent variants.
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { BentoMetricCard } from "@/components/ui/BentoMetricCard";

describe("BentoMetricCard", () => {
  it("renders label text", () => {
    render(<BentoMetricCard label="Total Documents" value={42} />);
    expect(screen.getByText("Total Documents")).toBeInTheDocument();
  });

  it("renders numeric value", () => {
    render(<BentoMetricCard label="Count" value={99} />);
    expect(screen.getByText("99")).toBeInTheDocument();
  });

  it("renders string value", () => {
    render(<BentoMetricCard label="Rate" value="98.5%" />);
    expect(screen.getByText("98.5%")).toBeInTheDocument();
  });

  it("renders unit text when provided", () => {
    render(<BentoMetricCard label="Thời gian xử lý" value={24} unit="hrs" />);
    expect(screen.getByText("hrs")).toBeInTheDocument();
  });

  it("does not render unit when unit is omitted", () => {
    render(<BentoMetricCard label="Count" value={10} />);
    expect(screen.queryByText("hrs")).not.toBeInTheDocument();
  });

  it("renders trend text when provided", () => {
    render(<BentoMetricCard label="Docs" value={5} trend="+12% this week" />);
    expect(screen.getByText("+12% this week")).toBeInTheDocument();
  });

  it("does not render trend when trend is omitted", () => {
    render(<BentoMetricCard label="Docs" value={5} />);
    expect(screen.queryByText(/this week/)).not.toBeInTheDocument();
  });

  it("applies md:col-span-2 class when wide={true}", () => {
    const { container } = render(
      <BentoMetricCard label="Wide Card" value={1} wide={true} />,
    );
    expect(container.firstChild).toHaveClass("md:col-span-2");
  });

  it("does not apply md:col-span-2 when wide is omitted", () => {
    const { container } = render(
      <BentoMetricCard label="Normal Card" value={1} />,
    );
    expect(container.firstChild).not.toHaveClass("md:col-span-2");
  });

  it("does not apply md:col-span-2 when wide={false}", () => {
    const { container } = render(
      <BentoMetricCard label="Normal Card" value={1} wide={false} />,
    );
    expect(container.firstChild).not.toHaveClass("md:col-span-2");
  });

  it("renders decorative orb with aria-hidden", () => {
    const { container } = render(
      <BentoMetricCard label="Label" value={0} />,
    );
    const orb = container.querySelector("[aria-hidden='true']");
    expect(orb).toBeInTheDocument();
  });

  it("renders with primary accent without crashing", () => {
    render(<BentoMetricCard label="Primary" value={1} accent="primary" />);
    expect(screen.getByText("Primary")).toBeInTheDocument();
  });

  it("renders with secondary accent without crashing", () => {
    render(<BentoMetricCard label="Secondary" value={2} accent="secondary" />);
    expect(screen.getByText("Secondary")).toBeInTheDocument();
  });

  it("renders with surface accent without crashing", () => {
    render(<BentoMetricCard label="Surface" value={3} accent="surface" />);
    expect(screen.getByText("Surface")).toBeInTheDocument();
  });
});
