import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import StudentLayout from "../layout";
import { getUserContext } from "@/lib/auth";

const replace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/lib/auth", () => ({
  getUserContext: vi.fn(),
}));

vi.mock("@/components/layout/TopNav", () => ({
  TopNav: () => <nav>Student nav</nav>,
}));

const mockedGetUserContext = vi.mocked(getUserContext);

describe("StudentLayout", () => {
  beforeEach(() => {
    replace.mockClear();
    mockedGetUserContext.mockReset();
  });

  it("redirects unauthenticated users to login without rendering children", async () => {
    mockedGetUserContext.mockReturnValue(null);

    render(<StudentLayout>Protected student content</StudentLayout>);

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("Protected student content")).not.toBeInTheDocument();
  });

  it("redirects non-student users to login without rendering children", async () => {
    mockedGetUserContext.mockReturnValue({
      id: "staff-1",
      email: "staff@test.local",
      role: "STAFF",
      dept_id: "dept-1",
    });

    render(<StudentLayout>Protected student content</StudentLayout>);

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("Protected student content")).not.toBeInTheDocument();
  });

  it("renders children for student users", () => {
    mockedGetUserContext.mockReturnValue({
      id: "student-1",
      email: "student@test.local",
      role: "STUDENT",
      dept_id: null,
    });

    render(<StudentLayout>Protected student content</StudentLayout>);

    expect(replace).not.toHaveBeenCalled();
    expect(screen.getByText("Protected student content")).toBeInTheDocument();
  });
});
