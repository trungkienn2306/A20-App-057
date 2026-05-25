import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminLayout from "../layout";
import { getUserContext } from "@/lib/auth";

const replace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/lib/auth", () => ({
  getUserContext: vi.fn(),
}));

vi.mock("@/components/layout/TopNavBar", () => ({
  TopNavBar: () => <nav>Admin nav</nav>,
}));

vi.mock("@/components/admin-chat", () => ({
  AdminChatWidget: () => <div>Admin chat</div>,
}));

const mockedGetUserContext = vi.mocked(getUserContext);

describe("AdminLayout", () => {
  beforeEach(() => {
    replace.mockClear();
    mockedGetUserContext.mockReset();
  });

  it("redirects unauthenticated users to login without rendering children", async () => {
    mockedGetUserContext.mockReturnValue(null);

    render(<AdminLayout>Protected admin content</AdminLayout>);

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("Protected admin content")).not.toBeInTheDocument();
  });

  it("redirects non-admin users to login without rendering children", async () => {
    mockedGetUserContext.mockReturnValue({
      id: "student-1",
      email: "student@test.local",
      role: "STUDENT",
      dept_id: null,
    });

    render(<AdminLayout>Protected admin content</AdminLayout>);

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("Protected admin content")).not.toBeInTheDocument();
  });

  it("renders children for admin users", () => {
    mockedGetUserContext.mockReturnValue({
      id: "admin-1",
      email: "admin@test.local",
      role: "ADMIN",
      dept_id: null,
    });

    render(<AdminLayout>Protected admin content</AdminLayout>);

    expect(replace).not.toHaveBeenCalled();
    expect(screen.getByText("Protected admin content")).toBeInTheDocument();
  });
});
