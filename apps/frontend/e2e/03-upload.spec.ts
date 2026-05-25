/**
 * E2E — Student Upload Flow
 * =========================
 * Tests:
 *  1. Upload page renders heading and form
 *  2. Validation: submit without document type shows error
 *  3. Successful submit → redirect to /student/documents
 *  4. Backend returns correct 202 for valid file upload (API-level assertion)
 */

import { test, expect } from "@playwright/test"
import { loginViaApi, BACKEND_URL, makeFakePdfBuffer } from "./helpers"

/**
 * Helper: open Radix Select and pick an option by partial text.
 * Radix renders options in a Portal so we must use page.getByRole("option").
 */
async function selectDocumentType(
  page: import("@playwright/test").Page,
  optionText: string | RegExp
) {
  await page.getByRole("combobox").click()
  await page.waitForSelector('[role="option"]', { timeout: 5_000 })
  await page.getByRole("option", { name: optionText }).first().click()
}

test.describe("Document Upload", () => {
  test.beforeEach(async ({ page }) => {
    await loginViaApi(page)
    await page.goto("/student/upload")
    await page.waitForURL(/\/student\/upload/)
    await page.waitForLoadState("networkidle")
  })

  test("upload page renders heading and form", async ({ page }) => {
    await expect(page.getByRole("heading", { name: /Nộp đơn mới/i })).toBeVisible()
    // Document type selector
    await expect(page.getByRole("combobox")).toBeVisible()
    // Submit button (tiếng Việt đúng dấu)
    await expect(page.getByRole("button", { name: /Nộp hồ sơ/i })).toBeVisible()
  })

  test("shows error when submitting with no document type", async ({ page }) => {
    await page.getByRole("button", { name: /Nộp hồ sơ/i }).click()
    await expect(page.getByText(/Vui lòng chọn loại đơn/i)).toBeVisible({ timeout: 5_000 })
  })

  test("successful submit redirects to documents page", async ({ page }) => {
    await selectDocumentType(page, /Don xin chung nhan/i)
    await page.getByRole("button", { name: /Nộp hồ sơ/i }).click()
    await page.waitForURL(/\/student\/documents$/, { timeout: 25_000 })
    expect(page.url()).toMatch(/\/student\/documents$/)
  })
})

// ──────────────────────────────────────────────────
// API-level upload test (bypasses UI)
// ──────────────────────────────────────────────────
test.describe("Upload API", () => {
  test("POST /api/v1/documents/upload returns 202 with PENDING_AI status", async ({
    request,
  }) => {
    const loginResp = await request.post(`${BACKEND_URL}/api/v1/auth/login`, {
      data: { email: "student_e2e@test.edu.vn", password: "Test@1234" },
    })
    expect(loginResp.ok()).toBeTruthy()
    const { access_token } = await loginResp.json()

    const pdfBuf = makeFakePdfBuffer()
    const uploadResp = await request.post(
      `${BACKEND_URL}/api/v1/documents/upload`,
      {
        headers: { Authorization: `Bearer ${access_token}` },
        multipart: {
          file: {
            name: "api_test.pdf",
            mimeType: "application/pdf",
            buffer: pdfBuf,
          },
          doc_type_id: "1",
        },
      }
    )

    expect(uploadResp.status()).toBe(202)
    const body = await uploadResp.json()
    expect(body).toMatchObject({
      document_id: expect.any(Number),
      status: "PENDING_AI",
      file_url: expect.any(String),
    })
  })
})
