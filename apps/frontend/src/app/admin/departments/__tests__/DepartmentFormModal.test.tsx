/**
 * Unit tests for DepartmentFormModal — Zod validation rules.
 * Submitting invalid data shows error messages; valid data calls onSubmit.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DepartmentFormModal } from "@/app/admin/departments/DepartmentFormModal";

const defaultProps = {
  initial: null,
  isPending: false,
  onSubmit: vi.fn(),
  onClose: vi.fn(),
};

describe("DepartmentFormModal — Zod validation", () => {
  it("shows error when name is empty on submit", async () => {
    const user = userEvent.setup();
    render(<DepartmentFormModal {...defaultProps} />);

    await user.click(screen.getByRole("button", { name: /tạo mới/i }));

    await waitFor(() => {
      expect(screen.getByText(/tên phòng ban không được để trống/i)).toBeInTheDocument();
    });
  });

  it("shows error when code contains lowercase letters", async () => {
    const user = userEvent.setup();
    render(<DepartmentFormModal {...defaultProps} />);

    await user.type(screen.getByPlaceholderText(/phong_ctsv/i), "phong_ctsv");
    await user.click(screen.getByRole("button", { name: /tạo mới/i }));

    await waitFor(() => {
      expect(screen.getByText(/chỉ dùng chữ in hoa/i)).toBeInTheDocument();
    });
  });

  it("shows error when code exceeds 20 characters", async () => {
    const user = userEvent.setup();
    render(<DepartmentFormModal {...defaultProps} />);

    await user.type(
      screen.getByPlaceholderText(/phong_ctsv/i),
      "ABCDEFGHIJKLMNOPQRSTU", // 21 chars
    );
    await user.click(screen.getByRole("button", { name: /tạo mới/i }));

    await waitFor(() => {
      expect(screen.getByText(/tối đa 20 ký tự/i)).toBeInTheDocument();
    });
  });

  it("calls onSubmit with valid data", async () => {
    const onSubmit = vi.fn();
    const user = userEvent.setup();
    render(<DepartmentFormModal {...defaultProps} onSubmit={onSubmit} />);

    await user.type(screen.getByPlaceholderText(/phòng công tác sinh viên/i), "Phòng Đào Tạo");
    await user.type(screen.getByPlaceholderText(/phong_ctsv/i), "PHONG_DT");
    await user.click(screen.getByRole("button", { name: /tạo mới/i }));

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledOnce();
      const [args] = onSubmit.mock.calls[0];
      expect(args.name).toBe("Phòng Đào Tạo");
      expect(args.code).toBe("PHONG_DT");
    });
  });

  it("renders 'Sửa phòng ban' title when initial is provided", () => {
    const initial = {
      id: "uuid-123",
      name: "Existing Dept",
      code: "EXIST",
      type: "OFFICE" as const,
      created_at: "2024-01-01T00:00:00Z",
    };
    render(<DepartmentFormModal {...defaultProps} initial={initial} />);
    expect(screen.getByText("Sửa phòng ban")).toBeInTheDocument();
  });

  it("pre-fills fields when editing an existing department", () => {
    const initial = {
      id: "uuid-456",
      name: "Khoa CNTT",
      code: "CNTT",
      type: "FACULTY" as const,
      created_at: "2024-01-01T00:00:00Z",
    };
    render(<DepartmentFormModal {...defaultProps} initial={initial} />);

    expect(screen.getByDisplayValue("Khoa CNTT")).toBeInTheDocument();
    expect(screen.getByDisplayValue("CNTT")).toBeInTheDocument();
  });

  it("calls onClose when cancel button is clicked", async () => {
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<DepartmentFormModal {...defaultProps} onClose={onClose} />);

    await user.click(screen.getByRole("button", { name: /hủy/i }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("disables submit button while isPending", () => {
    render(<DepartmentFormModal {...defaultProps} isPending />);
    expect(screen.getByRole("button", { name: /đang lưu/i })).toBeDisabled();
  });
});
