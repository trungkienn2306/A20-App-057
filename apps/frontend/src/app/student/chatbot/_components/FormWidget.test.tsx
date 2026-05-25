import React from "react"
import { render, screen, fireEvent, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { vi } from "vitest"
import { FormWidget } from "./FormWidget"
import type { FormAction } from "./useStudentChat"

beforeAll(() => {
  Element.prototype.hasPointerCapture ??= vi.fn(() => false)
  Element.prototype.setPointerCapture ??= vi.fn()
  Element.prototype.releasePointerCapture ??= vi.fn()
  Element.prototype.scrollIntoView ??= vi.fn()
  global.ResizeObserver ??= class ResizeObserver {
    observe = vi.fn()
    unobserve = vi.fn()
    disconnect = vi.fn()
  }
})

function makeAction(overrides?: Partial<FormAction>): FormAction {
  return {
    doc_type_id: "dt-001",
    doc_type_name: "Đơn xin nghỉ học",
    form_schema: {
      fields: [
        { id: "reason", type: "PARAGRAPH", label: "Lý do", required: true },
        {
          id: "semester",
          type: "DROPDOWN",
          label: "Học kỳ",
          required: true,
          options: ["HK1", "HK2"],
        },
      ],
    },
    ...overrides,
  }
}

describe("FormWidget", () => {
  it("renders fields from schema.fields and submits values", async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    render(
      <FormWidget
        formAction={makeAction()}
        onSubmit={onSubmit}
        onCancel={vi.fn()}
        isLoading={false}
      />,
    )

    const reason = screen.getByLabelText(/lý do/i)
    expect(reason).toBeInTheDocument()

    const semester = screen.getByLabelText(/học kỳ/i)
    expect(semester).toBeInTheDocument()

    await user.type(reason, "Em cần tạm nghỉ")
    await user.click(semester)
    await user.click(screen.getByRole("option", { name: "HK1" }))

    fireEvent.click(screen.getByRole("button", { name: /nộp đơn/i }))

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalled()
      const submitted = onSubmit.mock.calls[0][0]
      expect(submitted).toEqual(
        expect.objectContaining({
          reason: "Em cần tạm nghỉ",
          semester: "HK1",
        }),
      )
    })
  })

  it("submits MULTI_CHOICE as array values", async () => {
    const onSubmit = vi.fn()
    render(
      <FormWidget
        formAction={makeAction({
          form_schema: {
            fields: [
              {
                id: "targets",
                type: "MULTI_CHOICE",
                label: "Đối tượng",
                required: true,
                options: ["Sinh viên", "Phụ huynh"],
              },
            ],
          },
        })}
        onSubmit={onSubmit}
        onCancel={vi.fn()}
        isLoading={false}
      />,
    )

    fireEvent.click(screen.getByLabelText(/sinh viên/i))
    fireEvent.click(screen.getByLabelText(/phụ huynh/i))
    fireEvent.click(screen.getByRole("button", { name: /nộp đơn/i }))

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalled()
      const submitted = onSubmit.mock.calls[0][0]
      expect(submitted.targets).toEqual(["Sinh viên", "Phụ huynh"])
    })
  })

  it("renders empty-form helper when schema has no fields/properties", () => {
    render(
      <FormWidget
        formAction={makeAction({ form_schema: {} })}
        onSubmit={vi.fn()}
        onCancel={vi.fn()}
        isLoading={false}
      />,
    )

    expect(screen.getByText(/không yêu cầu thông tin bổ sung/i)).toBeInTheDocument()
  })
})
