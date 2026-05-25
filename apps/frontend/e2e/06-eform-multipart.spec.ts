import { test, expect } from "@playwright/test"
import { BACKEND_URL, TEST_STUDENT, makeFakePdfBuffer } from "./helpers"

type MultipartFile = {
  name: string
  mimeType: string
  buffer: Buffer
}

type MultipartValue = string | number | boolean | MultipartFile

function buildRequiredFieldValue(field: Record<string, unknown>): unknown {
  const type = String(field.type ?? "").toUpperCase()
  const options = Array.isArray(field.options) ? field.options : []

  switch (type) {
    case "NUMBER":
    case "SCALE":
      return 5
    case "MULTI_CHOICE":
      return options.length > 0 ? [String(options[0])] : ["Default option"]
    case "SINGLE_CHOICE":
    case "DROPDOWN":
      return options.length > 0 ? String(options[0]) : "Default option"
    case "DATE":
      return "2026-04-18"
    case "EMAIL":
      return "student_e2e@test.edu.vn"
    case "PARAGRAPH":
      return "Test e-form multipart submission"
    default:
      return "Test value"
  }
}

test("POST /api/v1/documents/e-form accepts multipart payload with file__<field_id>", async ({ request }) => {
  const loginResp = await request.post(`${BACKEND_URL}/api/v1/auth/login`, {
    data: {
      email: TEST_STUDENT.email,
      password: TEST_STUDENT.password,
    },
  })
  expect(loginResp.ok()).toBeTruthy()
  const { access_token } = await loginResp.json()

  const docTypesResp = await request.get(`${BACKEND_URL}/api/v1/document-types`, {
    params: { page: 1, size: 200 },
  })
  expect(docTypesResp.ok()).toBeTruthy()
  const docTypesBody = await docTypesResp.json()
  const docTypes = Array.isArray(docTypesBody.items) ? docTypesBody.items : []

  const targetDocType = docTypes.find((item: Record<string, unknown>) => {
    if (item.allow_eform !== true) {
      return false
    }
    const schema = item.form_schema as Record<string, unknown> | null | undefined
    const fields = Array.isArray(schema?.fields) ? schema.fields : []
    return fields.some(
      (field) => String((field as Record<string, unknown>).type ?? "").toUpperCase() === "FILE_UPLOAD",
    )
  }) as Record<string, unknown> | undefined

  if (!targetDocType) {
    test.skip(true, "No e-form document type with FILE_UPLOAD field found in seed data")
    return
  }

  const schema = (targetDocType.form_schema as Record<string, unknown>) ?? {}
  const fields = Array.isArray(schema.fields) ? (schema.fields as Array<Record<string, unknown>>) : []

  const formDataPayload: Record<string, unknown> = {}
  const multipart: Record<string, MultipartValue> = {
    doc_type_id: String(targetDocType.id),
  }

  for (const field of fields) {
    const fieldId = String(field.id ?? "")
    if (!fieldId) {
      continue
    }
    const type = String(field.type ?? "").toUpperCase()
    const required = Boolean(field.required)

    if (type === "FILE_UPLOAD") {
      multipart[`file__${fieldId}`] = {
        name: `${fieldId}.pdf`,
        mimeType: "application/pdf",
        buffer: makeFakePdfBuffer(),
      }
      continue
    }

    if (required) {
      formDataPayload[fieldId] = buildRequiredFieldValue(field)
    }
  }

  multipart.form_data = JSON.stringify(formDataPayload)

  const submitResp = await request.post(`${BACKEND_URL}/api/v1/documents/e-form`, {
    headers: { Authorization: `Bearer ${access_token}` },
    multipart,
  })

  expect(submitResp.status()).toBe(201)
  const body = await submitResp.json()
  expect(body.document_id).toBeTruthy()
  expect(body.status).toBe("ROUTED_STEP_0")
})
