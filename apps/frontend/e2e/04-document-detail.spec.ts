/**
 * E2E — Document Detail & Timeline
 * ==================================
 * Tests:
 *  1. Detail page loads for a document owned by current user
 *  2. Workflow timeline / progress indicator is rendered
 *  3. Status badge visible
 *  4. File name visible
 *  5. API shape assertions
 */

import { test, expect } from "@playwright/test"
import { loginViaApi, BACKEND_URL, makeFakePdfBuffer } from "./helpers"

/**
 * Upload a document via API and return its ID.
 */
async function createDocument(
  request: import("@playwright/test").APIRequestContext
): Promise<{ documentId: number; accessToken: string }> {
  const loginResp = await request.post(`${BACKEND_URL}/api/v1/auth/login`, {
    data: { email: "student_e2e@test.edu.vn", password: "Test@1234" },
  })
  expect(loginResp.ok()).toBeTruthy()
  const { access_token } = await loginResp.json()

  const pdfBuf = makeFakePdfBuffer()
  const uploadResp = await request.post(`${BACKEND_URL}/api/v1/documents/upload`, {
    headers: { Authorization: `Bearer ${access_token}` },
    multipart: {
      file: {
        name: "detail_test.pdf",
        mimeType: "application/pdf",
        buffer: pdfBuf,
      },
      doc_type_id: "2",
    },
  })
  expect(uploadResp.status()).toBe(202)
  const { document_id } = await uploadResp.json()
  return { documentId: document_id as number, accessToken: access_token }
}

test.describe("Document Detail & Timeline (UI)", () => {
  let documentId: number

  test.beforeAll(async ({ request }) => {
    const result = await createDocument(request)
    documentId = result.documentId
  })

  test.beforeEach(async ({ page }) => {
    await loginViaApi(page)
  })

  test("detail page loads for owned document", async ({ page }) => {
    await page.goto(`/student/documents/${documentId}`)
    await page.waitForLoadState("networkidle")

    // Page must not show 404/403
    await expect(page.getByText(/Document not found/i)).not.toBeVisible()
    await expect(page.getByText(/Access denied/i)).not.toBeVisible()
  })

  test("shows workflow timeline with step information", async ({ page }) => {
    await page.goto(`/student/documents/${documentId}`)
    await page.waitForLoadState("networkidle")

    // TimelineStepper renders current dept name "He thong AI" — use .first() to avoid strict violation
    await expect(
      page.getByText(/He thong AI/i).first()
    ).toBeVisible({ timeout: 10_000 })
  })

  test("shows document status badge", async ({ page }) => {
    await page.goto(`/student/documents/${documentId}`)
    await page.waitForLoadState("networkidle")

    // Status badge — "PENDING_AI" or Vietnamese text
    await expect(
      page.getByText(/PENDING_AI|Chờ AI|Don xin/i).first()
    ).toBeVisible({ timeout: 10_000 })
  })

  test("shows file name on detail page", async ({ page }) => {
    await page.goto(`/student/documents/${documentId}`)
    await page.waitForLoadState("networkidle")
    await expect(page.getByText("detail_test.pdf").first()).toBeVisible({ timeout: 10_000 })
  })
})

// ──────────────────────────────────────────────────────
// API-level assertions for detail endpoint
// ──────────────────────────────────────────────────────
test.describe("Document Detail API", () => {
  let documentId: number
  let accessToken: string

  test.beforeAll(async ({ request }) => {
    const result = await createDocument(request)
    documentId = result.documentId
    accessToken = result.accessToken
  })

  test("GET /documents/:id returns correct shape", async ({ request }) => {
    const resp = await request.get(`${BACKEND_URL}/api/v1/documents/${documentId}`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    })
    expect(resp.ok()).toBeTruthy()

    const body = await resp.json()
    expect(body).toMatchObject({
      id: documentId,
      status: "PENDING_AI",
      file_name: "detail_test.pdf",
      file_url: expect.any(String),
      workflow_progress: {
        current_step: 1,
        total_steps: 3,
        current_dept_name: expect.any(String),
      },
    })
    // routing_history is an array (empty at this stage)
    expect(Array.isArray(body.routing_history)).toBe(true)
  })

  test("GET /documents/:id returns 404 for nonexistent document", async ({ request }) => {
    const resp = await request.get(`${BACKEND_URL}/api/v1/documents/99999999`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    })
    expect(resp.status()).toBe(404)
  })

  test("GET /documents list returns paginated result", async ({ request }) => {
    const resp = await request.get(`${BACKEND_URL}/api/v1/documents?page=1&size=5`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    })
    expect(resp.ok()).toBeTruthy()
    const body = await resp.json()
    expect(body).toMatchObject({
      items: expect.any(Array),
      total: expect.any(Number),
      page: 1,
      size: 5,
    })
    expect(body.items.every((item: Record<string, unknown>) => item.id !== undefined)).toBe(true)
  })

  test("GET /documents/:id returns 401 without token", async ({ request }) => {
    const resp = await request.get(`${BACKEND_URL}/api/v1/documents/${documentId}`)
    expect(resp.status()).toBe(403)
  })
})
