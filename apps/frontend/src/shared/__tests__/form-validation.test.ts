import {
  validateRequired,
  validateFieldType,
  validateConditional,
  buildZodSchema,
} from "../form-validation"
import type { FieldDefinition, ConditionalRule } from "../form-validation"

describe("form-validation", () => {
  describe("validateRequired", () => {
    it("returns error message when required field is empty string", () => {
      expect(validateRequired("", true)).toBe("Trường này là bắt buộc")
    })

    it("returns null when required field has value", () => {
      expect(validateRequired("Nguyễn Văn A", true)).toBeNull()
    })

    it("returns null when field is not required and empty", () => {
      expect(validateRequired("", false)).toBeNull()
    })

    it("returns error when required field is null", () => {
      expect(validateRequired(null, true)).toBe("Trường này là bắt buộc")
    })

    it("returns error when required field is undefined", () => {
      expect(validateRequired(undefined, true)).toBe("Trường này là bắt buộc")
    })

    it("returns null for whitespace-only when not required", () => {
      expect(validateRequired("   ", false)).toBeNull()
    })
  })

  describe("validateFieldType", () => {
    it("validates text type - passes any non-empty string", () => {
      expect(validateFieldType("Hello", "text")).toBeNull()
    })

    it("validates textarea type - passes multi-line string", () => {
      expect(validateFieldType("Line 1\nLine 2", "textarea")).toBeNull()
    })

    it("validates number type - passes numeric string", () => {
      expect(validateFieldType("123", "number")).toBeNull()
    })

    it("validates number type - passes decimal numeric string", () => {
      expect(validateFieldType("12.5", "number")).toBeNull()
    })

    it("validates number type - fails non-numeric string", () => {
      expect(validateFieldType("abc", "number")).toBe("Vui lòng nhập số hợp lệ")
    })

    it("validates number type - passes actual number", () => {
      expect(validateFieldType(42, "number")).toBeNull()
    })

    it("validates date type - passes ISO date string", () => {
      expect(validateFieldType("2026-04-01", "date")).toBeNull()
    })

    it("validates date type - fails invalid date string", () => {
      expect(validateFieldType("not-a-date", "date")).toBe(
        "Vui lòng nhập ngày hợp lệ",
      )
    })

    it("validates email type - passes valid email", () => {
      expect(validateFieldType("test@example.com", "email")).toBeNull()
    })

    it("validates email type - fails invalid email", () => {
      expect(validateFieldType("not-email", "email")).toBe("Email không hợp lệ")
    })

    it("validates checkbox type - passes boolean", () => {
      expect(validateFieldType(true, "checkbox")).toBeNull()
      expect(validateFieldType(false, "checkbox")).toBeNull()
    })
  })

  describe("validateConditional", () => {
    const formValues: Record<string, string> = {
      loai_don: "nghi_phep",
      so_ngay: "3",
    }

    it("returns true when equals condition is met", () => {
      const condition: ConditionalRule = {
        field: "loai_don",
        operator: "equals",
        value: "nghi_phep",
      }
      expect(validateConditional(condition, formValues)).toBe(true)
    })

    it("returns false when equals condition is not met", () => {
      const condition: ConditionalRule = {
        field: "loai_don",
        operator: "equals",
        value: "khac",
      }
      expect(validateConditional(condition, formValues)).toBe(false)
    })

    it("returns true when not_equals condition is met", () => {
      const condition: ConditionalRule = {
        field: "loai_don",
        operator: "not_equals",
        value: "khac",
      }
      expect(validateConditional(condition, formValues)).toBe(true)
    })

    it("returns true when field is empty and operator is empty", () => {
      const condition: ConditionalRule = {
        field: "missing_field",
        operator: "empty",
        value: "",
      }
      expect(validateConditional(condition, formValues)).toBe(true)
    })

    it("returns true when field has value and operator is not_empty", () => {
      const condition: ConditionalRule = {
        field: "so_ngay",
        operator: "not_empty",
        value: "",
      }
      expect(validateConditional(condition, formValues)).toBe(true)
    })

    it("returns false when field has value and operator is empty", () => {
      const condition: ConditionalRule = {
        field: "so_ngay",
        operator: "empty",
        value: "",
      }
      expect(validateConditional(condition, formValues)).toBe(false)
    })
  })

  describe("buildZodSchema", () => {
    const fields: FieldDefinition[] = [
      { key: "full_name", label: "Họ tên", type: "text", required: true },
      { key: "reason", label: "Lý do", type: "textarea", required: false },
      { key: "days", label: "Số ngày", type: "number", required: true },
      {
        key: "has_attachment",
        label: "Có đính kèm",
        type: "checkbox",
        required: false,
      },
    ]

    it("rejects when required text field is empty", () => {
      const schema = buildZodSchema(fields)
      const result = schema.safeParse({
        full_name: "",
        reason: "",
        days: "5",
        has_attachment: false,
      })
      expect(result.success).toBe(false)
      if (!result.success) {
        expect(result.error.issues.some((i) => i.path[0] === "full_name")).toBe(
          true,
        )
      }
    })

    it("passes when all required fields are filled", () => {
      const schema = buildZodSchema(fields)
      const result = schema.safeParse({
        full_name: "Nguyễn Văn A",
        reason: "",
        days: "3",
        has_attachment: false,
      })
      expect(result.success).toBe(true)
    })

    it("rejects when required number field has non-numeric value", () => {
      const schema = buildZodSchema(fields)
      const result = schema.safeParse({
        full_name: "Test",
        reason: "",
        days: "abc",
        has_attachment: false,
      })
      expect(result.success).toBe(false)
      if (!result.success) {
        expect(result.error.issues.some((i) => i.path[0] === "days")).toBe(true)
      }
    })

    it("accepts optional textarea as empty string", () => {
      const schema = buildZodSchema(fields)
      const result = schema.safeParse({
        full_name: "Test",
        reason: "",
        days: "5",
        has_attachment: false,
      })
      expect(result.success).toBe(true)
    })
  })
})
