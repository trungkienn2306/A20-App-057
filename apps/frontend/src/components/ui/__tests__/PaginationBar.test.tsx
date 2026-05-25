/**
 * Unit tests for PaginationBar component.
 * Verifies null return for single pages, page buttons, aria-current,
 * prev/next disabled states, ellipsis for large ranges, and click handlers.
 *
 * Props: page (currentPage), pages (totalPages), onPageChange
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PaginationBar } from "@/components/ui/PaginationBar";

describe("PaginationBar", () => {
  it("returns null when totalPages <= 1", () => {
    const { container } = render(
      <PaginationBar page={1} pages={1} onPageChange={vi.fn()} />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("returns null when pages is 0", () => {
    const { container } = render(
      <PaginationBar page={1} pages={0} onPageChange={vi.fn()} />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("renders page buttons for small page counts (<=7)", () => {
    render(<PaginationBar page={1} pages={5} onPageChange={vi.fn()} />);
    expect(screen.getByLabelText("Trang 1")).toBeInTheDocument();
    expect(screen.getByLabelText("Trang 5")).toBeInTheDocument();
  });

  it("active page has aria-current=page", () => {
    render(<PaginationBar page={3} pages={5} onPageChange={vi.fn()} />);
    expect(screen.getByLabelText("Trang 3")).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("inactive pages do not have aria-current", () => {
    render(<PaginationBar page={3} pages={5} onPageChange={vi.fn()} />);
    expect(screen.getByLabelText("Trang 1")).not.toHaveAttribute("aria-current");
    expect(screen.getByLabelText("Trang 5")).not.toHaveAttribute("aria-current");
  });

  it("clicking a page button calls onPageChange with correct page number", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    render(<PaginationBar page={1} pages={5} onPageChange={onPageChange} />);
    await user.click(screen.getByLabelText("Trang 4"));
    expect(onPageChange).toHaveBeenCalledWith(4);
  });

  it("previous button is disabled when currentPage === 1", () => {
    render(<PaginationBar page={1} pages={5} onPageChange={vi.fn()} />);
    expect(screen.getByLabelText("Trang trước")).toBeDisabled();
  });

  it("next button is disabled when currentPage === totalPages", () => {
    render(<PaginationBar page={5} pages={5} onPageChange={vi.fn()} />);
    expect(screen.getByLabelText("Trang sau")).toBeDisabled();
  });

  it("prev and next buttons are enabled for middle pages", () => {
    render(<PaginationBar page={3} pages={5} onPageChange={vi.fn()} />);
    expect(screen.getByLabelText("Trang trước")).not.toBeDisabled();
    expect(screen.getByLabelText("Trang sau")).not.toBeDisabled();
  });

  it("shows ellipsis for large page ranges (totalPages=20, currentPage=10)", () => {
    render(<PaginationBar page={10} pages={20} onPageChange={vi.fn()} />);
    // The component uses Unicode ellipsis character (…) rendered as aria-hidden
    const ellipsisElements = screen
      .getAllByText("…")
      .filter((el) => el.getAttribute("aria-hidden") === "true");
    expect(ellipsisElements.length).toBeGreaterThan(0);
  });

  it("clicking prev decrements the page", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    render(<PaginationBar page={3} pages={5} onPageChange={onPageChange} />);
    await user.click(screen.getByLabelText("Trang trước"));
    expect(onPageChange).toHaveBeenCalledWith(2);
  });

  it("clicking next increments the page", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    render(<PaginationBar page={3} pages={5} onPageChange={onPageChange} />);
    await user.click(screen.getByLabelText("Trang sau"));
    expect(onPageChange).toHaveBeenCalledWith(4);
  });
});
