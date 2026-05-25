/**
 * Unit tests for FilterChipGroup component.
 * Verifies option rendering, aria-pressed state, onChange callbacks,
 * and button role for all chips.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FilterChipGroup } from "@/components/ui/FilterChipGroup";

const OPTIONS = [
  { label: "All", value: "all" },
  { label: "Pending", value: "pending" },
  { label: "Approved", value: "approved" },
];

describe("FilterChipGroup", () => {
  it("renders all option labels", () => {
    render(
      <FilterChipGroup options={OPTIONS} value="all" onChange={vi.fn()} />,
    );
    expect(screen.getByText("All")).toBeInTheDocument();
    expect(screen.getByText("Pending")).toBeInTheDocument();
    expect(screen.getByText("Approved")).toBeInTheDocument();
  });

  it("selected option has aria-pressed=true", () => {
    render(
      <FilterChipGroup options={OPTIONS} value="pending" onChange={vi.fn()} />,
    );
    expect(screen.getByText("Pending").closest("button")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("unselected options have aria-pressed=false", () => {
    render(
      <FilterChipGroup options={OPTIONS} value="pending" onChange={vi.fn()} />,
    );
    expect(screen.getByText("All").closest("button")).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    expect(screen.getByText("Approved").closest("button")).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });

  it("clicking an unselected chip calls onChange with that value", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <FilterChipGroup options={OPTIONS} value="all" onChange={onChange} />,
    );
    await user.click(screen.getByText("Pending"));
    expect(onChange).toHaveBeenCalledWith("pending");
  });

  it("clicking the selected chip still calls onChange with that value", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <FilterChipGroup options={OPTIONS} value="all" onChange={onChange} />,
    );
    await user.click(screen.getByText("All"));
    expect(onChange).toHaveBeenCalledWith("all");
  });

  it("all chips are rendered as buttons", () => {
    render(
      <FilterChipGroup options={OPTIONS} value="all" onChange={vi.fn()} />,
    );
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(OPTIONS.length);
  });

  it("renders empty list without crashing", () => {
    render(<FilterChipGroup options={[]} value="" onChange={vi.fn()} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
