import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ChatButton } from "../ChatButton";

const mockUsePathname = vi.fn<() => string | null>(() => "/student/documents");

vi.mock("next/navigation", () => ({
  usePathname: () => mockUsePathname(),
}));

// Mock the ChatWindow so we don't pull in WebSocket lifecycle in this test
vi.mock("../ChatWindow", () => ({
  ChatWindow: ({ open, onClose }: { open: boolean; onClose: () => void }) =>
    open ? (
      <div role="dialog" data-testid="chat-window">
        <button onClick={onClose}>Đóng</button>
      </div>
    ) : null,
}));

describe("ChatButton", () => {
  beforeEach(() => {
    mockUsePathname.mockReturnValue("/");
  });

  it("renders the floating action button", () => {
    render(<ChatButton />);
    const fab = screen.getByRole("button", { name: /Mở trợ lý/i });
    expect(fab).toBeInTheDocument();
  });

  it("opens the chat window when clicked", async () => {
    const user = userEvent.setup();
    render(<ChatButton />);
    const fab = screen.getByRole("button", { name: /Mở trợ lý/i });
    await user.click(fab);
    expect(screen.getByTestId("chat-window")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Đóng trợ lý/i }),
    ).toBeInTheDocument();
  });

  it("toggles back to closed on second click", async () => {
    const user = userEvent.setup();
    render(<ChatButton />);
    const fab = screen.getByRole("button", { name: /Mở trợ lý/i });
    await user.click(fab);
    await user.click(screen.getByRole("button", { name: /Đóng trợ lý/i }));
    expect(screen.queryByTestId("chat-window")).not.toBeInTheDocument();
  });

  it.each(["/login", "/admin/dashboard", "/staff/dashboard", "/student/documents", "/student/chatbot"])(
    "hides the floating button on %s",
    (pathname) => {
      mockUsePathname.mockReturnValue(pathname);

      render(<ChatButton />);

      expect(screen.queryByRole("button", { name: /Mở trợ lý/i })).not.toBeInTheDocument();
    },
  );

  it("renders safely when pathname is unavailable", () => {
    mockUsePathname.mockReturnValue(null);

    render(<ChatButton />);

    expect(screen.getByRole("button", { name: /Mở trợ lý/i })).toBeInTheDocument();
  });
});
