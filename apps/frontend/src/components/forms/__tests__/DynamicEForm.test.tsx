import React from "react"
import {
  render,
  screen,
  fireEvent,
  waitFor,
} from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { DynamicEForm } from "../DynamicEForm"
import type { FieldDefinition } from "@/shared/form-validation"

const fields: FieldDefinition[] = [
  { key: "full_name", label: "Họ và tên", type: "text", required: true },
  { key: "reason", label: "Lý do", type: "textarea", required: true },
  {
    key: "leave_type",
    label: "Loại nghỉ phép",
    type: "select",
    required: true,
    options: [
      { value: "sick", label: "Nghỉ ốm" },
      { value: "vacation", label: "Nghỉ phép năm" },
    ],
  },
  {
    key: "attachment_notes",
    label: "Ghi chú đính kèm",
    type: "text",
    required: false,
    visibleWhen: {
      field: "leave_type",
      operator: "equals",
      value: "sick",
    },
  },
]

describe("DynamicEForm", () => {
  it("renders text field with correct label", () => {
    render(<DynamicEForm fields={fields} onSubmit={jest.fn()} />)
    expect(screen.getByLabelText(/họ và tên/i)).toBeInTheDocument()
  })

  it("renders textarea field", () => {
    render(<DynamicEForm fields={fields} onSubmit={jest.fn()} />)
    expect(screen.getByLabelText(/lý do/i)).toBeInTheDocument()
  })

  it("hides conditional field initially when condition not met", () => {
    render(<DynamicEForm fields={fields} onSubmit={jest.fn()} />)
    expect(
      screen.queryByLabelText(/ghi chú đính kèm/i),
    ).not.toBeInTheDocument()
  })

  it("shows conditional field when condition is met", async () => {
    render(<DynamicEForm fields={fields} onSubmit={jest.fn()} />)
    const select = screen.getByRole("combobox")
    fireEvent.change(select, { target: { value: "sick" } })
    await waitFor(() => {
      expect(screen.getByLabelText(/ghi chú đính kèm/i)).toBeInTheDocument()
    })
  })

  it("shows validation error for empty required field on submit", async () => {
    render(<DynamicEForm fields={fields} onSubmit={jest.fn()} />)
    fireEvent.click(screen.getByRole("button", { name: /nộp đơn|submit/i }))
    await waitFor(() => {
      const errors = screen.getAllByText(/bắt buộc|required/i)
      expect(errors.length).toBeGreaterThan(0)
    })
  })

  it("calls onSubmit with correct data when form is valid", async () => {
    const user = userEvent.setup()
    const mockSubmit = jest.fn()
    render(<DynamicEForm fields={fields} onSubmit={mockSubmit} />)

    await user.type(screen.getByLabelText(/họ và tên/i), "Nguyễn Văn A")
    await user.type(screen.getByLabelText(/lý do/i), "Bị ốm cần nghỉ")
    fireEvent.change(screen.getByRole("combobox"), {
      target: { value: "vacation" },
    })

    fireEvent.click(screen.getByRole("button", { name: /nộp đơn|submit/i }))

    await waitFor(() => {
      expect(mockSubmit).toHaveBeenCalledWith(
        expect.objectContaining({
          full_name: "Nguyễn Văn A",
          reason: "Bị ốm cần nghỉ",
          leave_type: "vacation",
        }),
      )
    })
  })

  it("renders disabled submit button when isSubmitting=true", () => {
    render(<DynamicEForm fields={fields} onSubmit={jest.fn()} isSubmitting />)
    const btn = screen.getByRole("button", { name: /đang nộp|submitting/i })
    expect(btn).toBeDisabled()
  })

  it("renders number field", () => {
    const numFields: FieldDefinition[] = [
      { key: "days", label: "Số ngày nghỉ", type: "number", required: true },
    ]
    render(<DynamicEForm fields={numFields} onSubmit={jest.fn()} />)
    expect(screen.getByLabelText(/số ngày nghỉ/i)).toHaveAttribute(
      "type",
      "number",
    )
  })

  it("renders date field", () => {
    const dateFields: FieldDefinition[] = [
      {
        key: "start_date",
        label: "Ngày bắt đầu",
        type: "date",
        required: true,
      },
    ]
    render(<DynamicEForm fields={dateFields} onSubmit={jest.fn()} />)
    expect(screen.getByLabelText(/ngày bắt đầu/i)).toHaveAttribute(
      "type",
      "date",
    )
  })

  it("renders checkbox field", () => {
    const checkboxFields: FieldDefinition[] = [
      {
        key: "agree",
        label: "Tôi đồng ý với điều khoản",
        type: "checkbox",
        required: false,
      },
    ]
    render(<DynamicEForm fields={checkboxFields} onSubmit={jest.fn()} />)
    expect(
      screen.getByRole("checkbox", { name: /tôi đồng ý/i }),
    ).toBeInTheDocument()
  })
})
