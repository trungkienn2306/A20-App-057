import { z } from "zod"

export type FieldType =
  | "text"
  | "textarea"
  | "number"
  | "date"
  | "email"
  | "select"
  | "checkbox"

export type ConditionalOperator =
  | "equals"
  | "not_equals"
  | "empty"
  | "not_empty"

export interface ConditionalRule {
  field: string
  operator: ConditionalOperator
  value: string
}

export interface FieldOption {
  value: string
  label: string
}

export interface FieldDefinition {
  key: string
  label: string
  type: FieldType
  required: boolean
  options?: FieldOption[]
  placeholder?: string
  visibleWhen?: ConditionalRule
  requiredWhen?: ConditionalRule
}

// Validate whether a required field has a value
export function validateRequired(
  value: unknown,
  required: boolean,
): string | null {
  if (!required) return null
  if (value === null || value === undefined || value === "") {
    return "Trường này là bắt buộc"
  }
  return null
}

// Validate a value against a field type
export function validateFieldType(
  value: unknown,
  type: FieldType,
): string | null {
  if (value === null || value === undefined || value === "") return null

  switch (type) {
    case "number": {
      const num = Number(value)
      if (isNaN(num)) return "Vui lòng nhập số hợp lệ"
      return null
    }
    case "date": {
      const d = new Date(value as string)
      if (isNaN(d.getTime())) return "Vui lòng nhập ngày hợp lệ"
      return null
    }
    case "email": {
      const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
      if (!emailRegex.test(value as string)) return "Email không hợp lệ"
      return null
    }
    default:
      return null
  }
}

// Evaluate a conditional rule against current form values
export function validateConditional(
  rule: ConditionalRule,
  formValues: Record<string, unknown>,
): boolean {
  const fieldValue = formValues[rule.field]

  switch (rule.operator) {
    case "equals":
      return fieldValue === rule.value
    case "not_equals":
      return fieldValue !== rule.value
    case "empty":
      return fieldValue === undefined || fieldValue === null || fieldValue === ""
    case "not_empty":
      return fieldValue !== undefined && fieldValue !== null && fieldValue !== ""
    default:
      return false
  }
}

// Build a Zod schema from an array of FieldDefinition
export function buildZodSchema(
  fields: FieldDefinition[],
): z.ZodObject<Record<string, z.ZodTypeAny>> {
  const shape: Record<string, z.ZodTypeAny> = {}

  for (const field of fields) {
    let schema: z.ZodTypeAny

    if (field.type === "checkbox") {
      shape[field.key] = z.boolean()
      continue
    }

    if (field.required) {
      switch (field.type) {
        case "number":
          schema = z
            .string()
            .refine((v) => v !== "", { message: "Trường này là bắt buộc" })
            .refine((v) => !isNaN(Number(v)), {
              message: "Vui lòng nhập số hợp lệ",
            })
          break
        case "date":
          schema = z
            .string()
            .refine((v) => v !== "", { message: "Trường này là bắt buộc" })
            .refine((v) => !isNaN(new Date(v).getTime()), {
              message: "Vui lòng nhập ngày hợp lệ",
            })
          break
        case "email":
          schema = z
            .string()
            .min(1, { message: "Trường này là bắt buộc" })
            .email({ message: "Email không hợp lệ" })
          break
        default:
          schema = z.string().min(1, { message: "Trường này là bắt buộc" })
      }
    } else {
      switch (field.type) {
        case "number":
          schema = z
            .string()
            .optional()
            .default("")
            .refine((v) => v === "" || !isNaN(Number(v)), {
              message: "Vui lòng nhập số hợp lệ",
            })
          break
        case "date":
          schema = z
            .string()
            .optional()
            .default("")
            .refine((v) => v === "" || !isNaN(new Date(v).getTime()), {
              message: "Vui lòng nhập ngày hợp lệ",
            })
          break
        case "email":
          schema = z
            .string()
            .optional()
            .default("")
            .refine(
              (v) => v === "" || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v),
              { message: "Email không hợp lệ" },
            )
          break
        default:
          schema = z.string().optional().default("")
      }
    }

    shape[field.key] = schema
  }

  return z.object(shape)
}
