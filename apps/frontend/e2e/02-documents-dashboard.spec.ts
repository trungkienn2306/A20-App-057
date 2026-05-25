/**
 * E2E — Student Documents Dashboard
 * ====================================
 * Tests:
 *  1. Shows page heading after login
 *  2. No fatal errors loading documents
 *  3. "Nộp đơn mới" link goes to /student/upload
 */

import { test, expect } from "@playwright/test"
import { loginViaApi } from "./helpers"

test.describe("Student Documents Dashboard", () => {
  test.beforeEach(async ({ page }) => {
    await loginViaApi(page)
    await page.goto("/student/documents")
    await page.waitForLoadState("networkidle")
  })

  test("shows the page heading", async ({ page }) => {
    await expect(page.getByRole("heading", { name: /Hồ sơ của tôi/i })).toBeVisible()
    await expect(page.getByText(/Theo dõi trạng thái/i)).toBeVisible()
  })

  test("shows empty state or document list (never errors)", async ({ page }) => {
    // The page must not show a fatal error
    await expect(page.getByText(/Không thể tải danh sách/i)).not.toBeVisible()
  })

  test("Nộp đơn mới navigates to upload page", async ({ page }) => {
    // Use the nav link in TopNav (more specific)
    const uploadLink = page.getByRole("link", { name: /Nộp đơn mới/i }).first()
    await uploadLink.click()
    await expect(page).toHaveURL(/\/student\/upload/, { timeout: 10_000 })
  })
})
