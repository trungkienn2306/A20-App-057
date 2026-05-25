/**
 * E2E Helpers — AI20K-013
 * Shared utilities for Playwright test specs
 */

import { Page, expect } from "@playwright/test"

// ──────────────────────────────────────────────────
// Test credentials (must match seed_test_data.py)
// ──────────────────────────────────────────────────
export const TEST_STUDENT = {
  email: "student_e2e@test.edu.vn",
  password: "Test@1234",
  fullName: "Nguyen Van E2E",
}

export const BACKEND_URL =
  process.env.BACKEND_URL ?? "http://localhost:8000"

// ──────────────────────────────────────────────────
// Page Object Helpers
// ──────────────────────────────────────────────────

/**
 * Login via the UI form — navigates to /login, fills credentials, submits.
 * Waits until redirected to the student documents page.
 */
export async function loginAsStudent(page: Page): Promise<void> {
  await page.goto("/login")
  await expect(page).toHaveURL(/\/login/)

  await page.getByLabel("Email").fill(TEST_STUDENT.email)
  await page.getByLabel("Mật khẩu").fill(TEST_STUDENT.password)
  await page.getByRole("button", { name: /Đăng nhập/i }).click()

  // Should redirect to student documents
  await page.waitForURL(/\/student\/documents/, { timeout: 15_000 })
}

/**
 * Login via API (faster — skips UI, stores tokens in localStorage).
 * Use when the test cares about pages AFTER login, not the login flow itself.
 */
export async function loginViaApi(page: Page): Promise<void> {
  const resp = await page.request.post(`${BACKEND_URL}/api/v1/auth/login`, {
    data: { email: TEST_STUDENT.email, password: TEST_STUDENT.password },
  })

  if (!resp.ok()) {
    const body = await resp.text()
    throw new Error(
      `Login API failed ${resp.status()}: ${body}\n` +
        "Did you run 'python e2e/seed_test_data.py'?"
    )
  }

  const { access_token, refresh_token } = await resp.json()

  // Inject tokens into localStorage so the API client picks them up
  await page.goto("/login")
  await page.evaluate(
    ([at, rt]) => {
      localStorage.setItem("access_token", at)
      localStorage.setItem("refresh_token", rt)
    },
    [access_token, refresh_token]
  )
}

/**
 * Create a minimal PDF-like Blob that the backend will accept
 * (valid PDF magic bytes, size < 10 MB).
 */
export function makeFakePdfBuffer(): Buffer {
  // Minimal valid PDF header accepted by content-type check
  const header = "%PDF-1.4\n"
  const body = "1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
  return Buffer.from(header + body, "utf-8")
}
