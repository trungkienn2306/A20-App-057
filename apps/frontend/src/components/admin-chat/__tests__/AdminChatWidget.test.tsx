/**
 * AdminChatWidget test suite — Vitest + Testing Library
 *
 * Uses module mocks so no real WebSocket / API calls are made.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { fireEvent, render, screen, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// ── Mock adminChat service ───────────────────────────────────────────────────

const mockSendMessage = vi.fn();
const mockCreateChatSession = vi.fn();
const mockGetChatHistory = vi.fn();
const mockCreateChatWebSocket = vi.fn();
const mockConfirmAction = vi.fn();
const mockGetUserContext = vi.fn();

vi.mock("@/services/adminChat", () => ({
  sendMessage: (...args: unknown[]) => mockSendMessage(...args),
  confirmAction: (...args: unknown[]) => mockConfirmAction(...args),
  createChatSession: (...args: unknown[]) => mockCreateChatSession(...args),
  getChatHistory: (...args: unknown[]) => mockGetChatHistory(...args),
  createChatWebSocket: (...args: unknown[]) => mockCreateChatWebSocket(...args),
}));

// ── Mock auth ────────────────────────────────────────────────────────────────

vi.mock("@/lib/auth", () => ({
  getAccessToken: () => "test.jwt.token",
  getUserContext: () => mockGetUserContext(),
}));

// ── MockWebSocket ────────────────────────────────────────────────────────────

class MockWebSocket {
  static OPEN = 1;
  static CLOSED = 3;
  static instances: MockWebSocket[] = [];

  readyState = MockWebSocket.OPEN;
  onopen: ((ev: unknown) => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onclose: ((ev: unknown) => void) | null = null;
  onerror: ((ev: unknown) => void) | null = null;
  sent: string[] = [];

  constructor(public url: string) {
    MockWebSocket.instances.push(this);
    queueMicrotask(() => this.onopen?.(null));
  }

  send(data: string) {
    this.sent.push(data);
  }

  close() {
    this.readyState = MockWebSocket.CLOSED;
    this.onclose?.(null);
  }

  emit(message: unknown) {
    this.onmessage?.({ data: JSON.stringify(message) });
  }
}

// ── Import component AFTER mocks ─────────────────────────────────────────────

import { AdminChatWidget } from "../AdminChatWidget";
import { useAdminChatStore } from "@/store/adminChatStore";

// ── Helpers ──────────────────────────────────────────────────────────────────

function setupDefaults() {
  MockWebSocket.instances = [];
  (globalThis as unknown as { WebSocket: unknown }).WebSocket = MockWebSocket;

  mockCreateChatSession.mockResolvedValue({ session_id: "sess-admin-1" });
  mockGetChatHistory.mockResolvedValue([]);
  mockCreateChatWebSocket.mockImplementation(
    (sessionId: string, token: string) =>
      new MockWebSocket(`ws://test/${sessionId}?token=${token}`),
  );
  mockSendMessage.mockResolvedValue({
    session_id: "sess-admin-1",
    reply: "Xin chào!",
    requires_confirmation: false,
    confirmation_payload: null,
  });
  mockConfirmAction.mockResolvedValue({
    session_id: "sess-admin-1",
    reply: "Đã thực hiện thao tác.",
    requires_confirmation: false,
    confirmation_payload: null,
  });
  mockGetUserContext.mockReturnValue({
    id: "user-1",
    email: "admin@example.com",
    role: "ADMIN",
  });
}

// ── Tests ────────────────────────────────────────────────────────────────────

describe("AdminChatWidget", () => {
  beforeEach(() => {
    useAdminChatStore.getState().reset();
    setupDefaults();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
  });

  // ── 1. renders chat toggle button ──────────────────────────────────────────
  it("renders the floating chat toggle button", () => {
    render(<AdminChatWidget />);
    const btn = screen.getByRole("button", { name: /mở chat/i });
    expect(btn).toBeInTheDocument();
  });

  // ── 2. opens chat panel on button click ───────────────────────────────────
  it("opens the chat panel when toggle button is clicked", async () => {
    const user = userEvent.setup();
    render(<AdminChatWidget />);

    await user.click(screen.getByRole("button", { name: /mở chat/i }));

    const dialog = screen.getByRole("dialog", { name: /trợ lý quản trị/i });
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveClass(
      "h-[min(42rem,calc(100vh-8rem))]",
      "w-[min(34rem,calc(100vw-2rem))]",
    );
  });

  // ── 3. shows empty state hint ─────────────────────────────────────────────
  it.each([
    ["ADMIN", "Tôi muốn tạo phòng ban mới", "Hồ sơ nào đang chờ tôi xử lý?"],
    ["STAFF", "Hồ sơ nào đang chờ tôi xử lý?", "Tôi muốn tạo phòng ban mới"],
    ["APPROVER", "Hồ sơ nào cần tôi phê duyệt?", "Hồ sơ nào đang chờ tôi xử lý?"],
  ])("shows role-specific sample prompts for %s", async (role, expectedPrompt, hiddenPrompt) => {
    mockGetUserContext.mockReturnValue({
      id: "user-1",
      email: "user@example.com",
      role,
      dept_id: "dept-1",
    });

    const user = userEvent.setup();
    render(<AdminChatWidget />);
    await user.click(screen.getByRole("button", { name: /mở chat/i }));

    expect(screen.getByText(/bạn cần hỗ trợ quản trị/i)).toBeInTheDocument();
    expect(screen.getByText(expectedPrompt)).toBeInTheDocument();
    expect(screen.queryByText(hiddenPrompt)).not.toBeInTheDocument();
  });

  // ── 4. displays message history ───────────────────────────────────────────
  it("displays seeded message history on open", async () => {
    mockGetChatHistory.mockResolvedValue([
      { role: "user", content: "Xin chào" },
      { role: "assistant", content: "Tôi có thể giúp gì?" },
    ]);

    const user = userEvent.setup();
    render(<AdminChatWidget />);
    await user.click(screen.getByRole("button", { name: /mở chat/i }));

    await waitFor(() => {
      expect(screen.getByText("Xin chào")).toBeInTheDocument();
      expect(screen.getByText("Tôi có thể giúp gì?")).toBeInTheDocument();
    });
  });

  // ── 5. wraps assistant tables ─────────────────────────────────────────────
  it("wraps assistant tables in a horizontal overflow container", async () => {
    mockGetChatHistory.mockResolvedValue([
      {
        role: "assistant",
        content:
          "| ID | Tên phòng | Mã phòng |\n| --- | --- | --- |\n| 00000000-0000-0000-0000-000000000001 | Phòng Đào tạo | DAO_TAO |",
      },
    ]);

    const user = userEvent.setup();
    render(<AdminChatWidget />);
    await user.click(screen.getByRole("button", { name: /mở chat/i }));

    const table = await screen.findByRole("table");
    expect(table.parentElement).toHaveClass("overflow-x-auto");
    expect(table).toHaveClass("table-fixed", "text-[11px]");
    expect(table.querySelector("td")).toHaveClass("max-w-44", "break-words");
  });

  // ── 6. sends message on form submit ───────────────────────────────────────
  it("sends a message when the form is submitted", async () => {
    mockCreateChatWebSocket.mockImplementation(
      () =>
        ({
          readyState: 3,
          send: vi.fn(),
          close: vi.fn(),
          onopen: null,
          onclose: null,
          onerror: null,
          onmessage: null,
        }) as unknown as WebSocket,
    );

    const user = userEvent.setup();
    render(<AdminChatWidget />);
    await user.click(screen.getByRole("button", { name: /mở chat/i }));

    await waitFor(() =>
      expect(screen.getByRole("textbox")).toBeInTheDocument(),
    );

    await user.type(screen.getByRole("textbox"), "Thống kê hôm nay");
    await user.click(screen.getByRole("button", { name: /gửi/i }));

    await waitFor(() => {
      expect(screen.getByText("Thống kê hôm nay")).toBeInTheDocument();
      expect(screen.getByText("Xin chào!")).toBeInTheDocument();
    });
  });

  // ── 5. shows confirmation dialog for admin write ops ──────────────────────
  it("uses the dedicated confirmation API when requires_confirmation is true", async () => {
    mockSendMessage.mockResolvedValue({
      session_id: "sess-admin-1",
      reply: "Bạn muốn xóa người dùng?",
      requires_confirmation: true,
      confirmation_payload: { action: "delete_user", user_id: "u-42" },
    });

    // Use REST fallback path by returning a closed WS
    mockCreateChatWebSocket.mockImplementation(
      () => ({ readyState: 3, send: vi.fn(), close: vi.fn(), onopen: null, onclose: null, onerror: null, onmessage: null } as unknown as WebSocket),
    );

    const user = userEvent.setup();
    render(<AdminChatWidget />);
    await user.click(screen.getByRole("button", { name: /mở chat/i }));

    await waitFor(() =>
      expect(screen.getByRole("textbox")).toBeInTheDocument(),
    );

    await user.type(screen.getByRole("textbox"), "Xóa user 42");
    await user.click(screen.getByRole("button", { name: /gửi/i }));

    await waitFor(() => {
      expect(
        screen.getByRole("alertdialog", { name: /xác nhận thao tác/i }),
      ).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /xác nhận/i }));

    await waitFor(() => {
      expect(mockConfirmAction).toHaveBeenCalledWith("sess-admin-1", true);
      expect(screen.getByText("Đã thực hiện thao tác.")).toBeInTheDocument();
    });
    expect(mockSendMessage).toHaveBeenCalledTimes(1);
  });

  // ── 6. displays loading state while waiting for response ──────────────────
  it("shows loading indicator while awaiting response", async () => {
    // Never resolve so loading persists
    mockSendMessage.mockImplementation(() => new Promise(() => undefined));
    mockCreateChatWebSocket.mockImplementation(
      () => ({ readyState: 3, send: vi.fn(), close: vi.fn(), onopen: null, onclose: null, onerror: null, onmessage: null } as unknown as WebSocket),
    );

    const user = userEvent.setup();
    render(<AdminChatWidget />);
    await user.click(screen.getByRole("button", { name: /mở chat/i }));

    await waitFor(() =>
      expect(screen.getByRole("textbox")).toBeInTheDocument(),
    );

    await user.type(screen.getByRole("textbox"), "Câu hỏi");
    await user.click(screen.getByRole("button", { name: /gửi/i }));

    expect(
      screen.getByRole("status", { name: /trợ lý đang xử lý/i }),
    ).toBeInTheDocument();
    expect(screen.getByRole("textbox")).toBeDisabled();
    expect(screen.getByText("Đang tiếp nhận yêu cầu...")).toBeInTheDocument();
    expect(screen.queryByText("Đang truy vấn dữ liệu...")).not.toBeInTheDocument();
    expect(screen.getByRole("textbox")).toHaveAttribute(
      "placeholder",
      "Đang chờ trợ lý phản hồi...",
    );
    expect(screen.getByRole("button", { name: /gửi/i })).toBeDisabled();
  });

  it("advances the visible processing status while awaiting response", async () => {
    mockSendMessage.mockImplementation(() => new Promise(() => undefined));
    mockCreateChatWebSocket.mockImplementation(
      () => ({ readyState: 3, send: vi.fn(), close: vi.fn(), onopen: null, onclose: null, onerror: null, onmessage: null } as unknown as WebSocket),
    );

    render(<AdminChatWidget />);
    fireEvent.click(screen.getByRole("button", { name: /mở chat/i }));
    await waitFor(() =>
      expect(screen.getByRole("textbox")).toBeInTheDocument(),
    );

    vi.useFakeTimers();
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Câu hỏi đang xử lý" },
    });
    fireEvent.click(screen.getByRole("button", { name: /gửi/i }));

    expect(screen.getByText("Đang tiếp nhận yêu cầu...")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(1600);
    });

    expect(screen.getByText("Đang phân tích câu hỏi...")).toBeInTheDocument();
    vi.useRealTimers();
  });

  it("times out a stuck turn and restores the input", async () => {
    mockSendMessage.mockImplementation(() => new Promise(() => undefined));
    mockCreateChatWebSocket.mockImplementation(
      () => ({ readyState: 3, send: vi.fn(), close: vi.fn(), onopen: null, onclose: null, onerror: null, onmessage: null } as unknown as WebSocket),
    );

    render(<AdminChatWidget />);
    fireEvent.click(screen.getByRole("button", { name: /mở chat/i }));
    await waitFor(() =>
      expect(screen.getByRole("textbox")).toBeInTheDocument(),
    );

    vi.useFakeTimers();
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Câu hỏi bị treo" },
    });
    fireEvent.click(screen.getByRole("button", { name: /gửi/i }));

    await act(async () => {
      vi.advanceTimersByTime(50_000);
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /yêu cầu xử lý quá lâu/i,
      );
      expect(screen.getByRole("textbox")).not.toBeDisabled();
      expect(screen.queryByRole("button", { name: /thử lại/i })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /đặt lại chat/i })).not.toBeInTheDocument();
    });
  });

  // ── 7. shows error message on API failure ─────────────────────────────────
  it("shows an error message when the API call fails", async () => {
    mockSendMessage.mockRejectedValue(new Error("Network error"));
    mockCreateChatWebSocket.mockImplementation(
      () => ({ readyState: 3, send: vi.fn(), close: vi.fn(), onopen: null, onclose: null, onerror: null, onmessage: null } as unknown as WebSocket),
    );

    const user = userEvent.setup();
    render(<AdminChatWidget />);
    await user.click(screen.getByRole("button", { name: /mở chat/i }));

    await waitFor(() =>
      expect(screen.getByRole("textbox")).toBeInTheDocument(),
    );

    await user.type(screen.getByRole("textbox"), "test");
    await user.click(screen.getByRole("button", { name: /gửi/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
  });

  // ── 8. closes chat on X click ─────────────────────────────────────────────
  it("closes the chat panel when the X button is clicked", async () => {
    const user = userEvent.setup();
    render(<AdminChatWidget />);

    await user.click(screen.getByRole("button", { name: /mở chat/i }));
    expect(
      screen.getByRole("dialog", { name: /trợ lý quản trị/i }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Đóng" }));
    expect(
      screen.queryByRole("dialog", { name: /trợ lý quản trị/i }),
    ).not.toBeInTheDocument();
  });

  // ── 9. maps expired token to re-login message ─────────────────────────────
  it("shows re-login message when admin token is expired", async () => {
    const expiredError = new Error("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
    (expiredError as Error & { status: number }).status = 401;
    mockSendMessage.mockRejectedValue(expiredError);
    mockCreateChatWebSocket.mockImplementation(
      () =>
        ({
          readyState: 3,
          send: vi.fn(),
          close: vi.fn(),
          onopen: null,
          onclose: null,
          onerror: null,
          onmessage: null,
        }) as unknown as WebSocket,
    );

    const user = userEvent.setup();
    render(<AdminChatWidget />);
    await user.click(screen.getByRole("button", { name: /mở chat/i }));
    await waitFor(() =>
      expect(screen.getByRole("textbox")).toBeInTheDocument(),
    );

    await user.type(screen.getByRole("textbox"), "hello");
    await user.click(screen.getByRole("button", { name: /gửi/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /phiên đăng nhập đã hết hạn/i,
      );
    });
  });
});
