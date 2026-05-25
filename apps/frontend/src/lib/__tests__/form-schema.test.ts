import { describe, it, expect } from "vitest"

import { buildZodSchema } from "../form-schema"
import type { FormField } from "@/types"

describe("form-schema NUMBER validation", () => {
  const requiredNumberField: FormField[] = [
    {
      id: "current_score",
      type: "NUMBER",
      label: "Điểm hiện tại",
      required: true,
      min: 0,
      max: 10,
    },
  ]

  it("accepts numeric values produced by number inputs", () => {
    const schema = buildZodSchema(requiredNumberField)
    const result = schema.safeParse({ current_score: 1 })

    expect(result.success).toBe(true)
  })

  it("rejects empty required NUMBER values", () => {
    const schema = buildZodSchema(requiredNumberField)
    const result = schema.safeParse({ current_score: undefined })

    expect(result.success).toBe(false)
  })

  it("rejects invalid NUMBER values", () => {
    const schema = buildZodSchema(requiredNumberField)
    const result = schema.safeParse({ current_score: Number.NaN })

    expect(result.success).toBe(false)
  })

  it("rejects NUMBER values outside configured bounds", () => {
    const schema = buildZodSchema(requiredNumberField)

    expect(schema.safeParse({ current_score: -1 }).success).toBe(false)
    expect(schema.safeParse({ current_score: 11 }).success).toBe(false)
  })

  it("accepts undefined optional NUMBER values", () => {
    const schema = buildZodSchema([
      { ...requiredNumberField[0], required: false },
    ])
    const result = schema.safeParse({ current_score: undefined })

    expect(result.success).toBe(true)
  })
})

describe("form-schema FILE_UPLOAD validation", () => {
  const requiredFileField: FormField[] = [
    {
      id: "attachments",
      type: "FILE_UPLOAD",
      label: "Attachments",
      required: true,
      allow_multiple: true,
    },
  ]

  it("accepts File[] values for required FILE_UPLOAD", () => {
    const schema = buildZodSchema(requiredFileField)
    const result = schema.safeParse({
      attachments: [new File(["a"], "a.pdf", { type: "application/pdf" })],
    })

    expect(result.success).toBe(true)
  })

  it("rejects empty File[] for required FILE_UPLOAD", () => {
    const schema = buildZodSchema(requiredFileField)
    const result = schema.safeParse({
      attachments: [],
    })

    expect(result.success).toBe(false)
  })
})
