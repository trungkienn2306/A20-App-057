/**
 * Shared utilities for dynamic form schema — used by both
 * the upload page and the e-form page.
 */

import { z } from "zod"
import type { FormField } from "@/types"

function isFilledFileValue(value: unknown): boolean {
  if (typeof File !== "undefined" && value instanceof File) {
    return true
  }
  if (typeof FileList !== "undefined" && value instanceof FileList) {
    return value.length > 0
  }
  if (typeof value === "string") {
    return value.trim().length > 0
  }
  if (Array.isArray(value)) {
    return value.some((item) =>
      (typeof File !== "undefined" && item instanceof File) ||
      (typeof item === "string" && item.trim().length > 0)
    )
  }
  return false
}

/**
 * Normalize fields from a DocumentType, supporting both
 * new form_schema and legacy required_fields formats.
 */
export function normalizeFieldsFromDocType(docType: {
  form_schema?: { fields?: FormField[] } | null
  required_fields?: Record<string, unknown> | null
}): FormField[] {
  const schemaFields = docType.form_schema?.fields
  if (Array.isArray(schemaFields) && schemaFields.length > 0) {
    return schemaFields.map((f, index) => ({
      ...f,
      id: f.id || `field_${index}`,
    }))
  }

  const legacy = docType.required_fields
  if (legacy && typeof legacy === "object") {
    return Object.entries(legacy).map(([key, value]) => {
      const typeHint = String(value).toLowerCase()
      const normalizedType: FormField["type"] =
        typeHint === "number" || typeHint === "integer" ? "NUMBER" : "SHORT_TEXT"
      return {
        id: key,
        type: normalizedType,
        label: key.replaceAll("_", " "),
        required: true,
      }
    })
  }

  return []
}

/**
 * Build a Zod validation schema dynamically from FormField[].
 */
export function buildZodSchema(
  fields: FormField[],
): z.ZodObject<Record<string, z.ZodTypeAny>> {
  const shape: Record<string, z.ZodTypeAny> = {}

  for (const field of fields) {
    let validator: z.ZodTypeAny

    switch (field.type) {
      case "SHORT_TEXT":
      case "PARAGRAPH": {
        let s = z.string()
        if (field.max_length)
          s = s.max(field.max_length, `Tối đa ${field.max_length} ký tự`)
        validator = field.required
          ? s.min(1, "Trường này là bắt buộc")
          : s.optional()
        break
      }
      case "NUMBER": {
        let n = z.number({
          required_error: "Trường này là bắt buộc",
          invalid_type_error: "Nhập số hợp lệ",
        })
        if (field.min !== undefined) {
          n = n.min(field.min, `Giá trị tối thiểu là ${field.min}`)
        }
        if (field.max !== undefined) {
          n = n.max(field.max, `Giá trị tối đa là ${field.max}`)
        }
        validator = field.required ? n : n.optional()
        break
      }
      case "DATE":
        validator = field.required
          ? z
              .string()
              .min(1, "Trường này là bắt buộc")
              .regex(/^\d{4}-\d{2}-\d{2}$/, "Ngày không hợp lệ")
          : z
              .string()
              .optional()
              .refine((v) => !v || /^\d{4}-\d{2}-\d{2}$/.test(v), {
                message: "Ngày không hợp lệ",
              })
        break
      case "EMAIL":
        validator = field.required
          ? z.string().min(1, "Trường này là bắt buộc").email("Email không hợp lệ")
          : z.string().optional()
        break
      case "SINGLE_CHOICE":
      case "DROPDOWN":
        validator = field.required
          ? z.string().min(1, "Vui lòng chọn một giá trị")
          : z.string().optional()
        break
      case "MULTI_CHOICE":
        validator = field.required
          ? z.array(z.string()).min(1, "Vui lòng chọn ít nhất một lựa chọn")
          : z.array(z.string()).optional()
        break
      case "SCALE": {
        const numMin = field.min ?? 1
        const numMax = field.max ?? 10
        const n = z.number().min(numMin).max(numMax)
        validator = field.required ? n : n.optional()
        break
      }
      case "FILE_UPLOAD":
        validator = field.required
          ? z
              .unknown()
              .refine((value) => isFilledFileValue(value), {
                message: "Vui lòng tải tệp lên",
              })
          : z
              .unknown()
              .optional()
              .refine(
                (value) =>
                  value === undefined ||
                  value === null ||
                  value === "" ||
                  isFilledFileValue(value),
                {
                  message: "Tệp tải lên không hợp lệ",
                },
              )
        break
      default:
        validator = z.any()
    }

    shape[field.id] = validator
  }

  return z.object(shape)
}
