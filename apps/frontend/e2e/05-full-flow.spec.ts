/**
 * E2E — Full End-to-End Flow
 * ===========================
 * The "happy path" covering the complete student journey:
 *
 *   1. Navigate to login page
 *   2. Login with valid credentials
 *   3. See student documents dashboard
 *   4. Navigate to upload page via TopNav
 *   5. Select document type + upload PDF
 *   6. Redirected to document detail /student/documents/:id
 *   7. Detail page shows timeline with PENDING_AI
 *   8. Status still visible after 5-second wait (polling check)
 *   9. Back to dashboard — no fatal error
 */

import { test, expect } from "@playwright/test"
import * as os from "os"
import * as path from "path"
import * as fs from "fs"
import { TEST_STUDENT, makeFakePdfBuffer } from "./helpers"

let tmpPdfPath: string

test.beforeAll(() => {
  tmpPdfPath = path.join(os.tmpdir(), "e2e_full_flow.pdf")
  fs.writeFileSync(tmpPdfPath, makeFakePdfBuffer())
})

test.afterAll(() => {
  if (fs.existsSync(tmpPdfPath)) fs.unlinkSync(tmpPdfPath)
})

test("Full student journey: login → dashboard → upload → timeline", async ({
  page,
}) => {
  // ── Step 1: Start at login page ──────────────────────────────
  await page.goto("/login")
  await expect(page).toHaveURL(/\/login/)
  await expect(page.getByLabel("Email")).toBeVisible()

  // ── Step 2: Login ────────────────────────────────────────────
  await page.getByLabel("Email").fill(TEST_STUDENT.email)
  await page.getByLabel("Mật khẩu").fill(TEST_STUDENT.password)

  await Promise.all([
    page.waitForURL(/\/student\/documents/, { timeout: 15_000 }),
    page.getByRole("button", { name: /Đăng nhập/i }).click(),
  ])

  // ── Step 3: Dashboard ────────────────────────────────────────
  await expect(page.getByRole("heading", { name: /Hồ sơ của tôi/i })).toBeVisible()
  await expect(page.getByText(/Không thể tải danh sách/i)).not.toBeVisible()

  // ── Step 4: Navigate to upload via TopNav ────────────────────
  await page.getByRole("link", { name: /Nộp đơn mới/i }).first().click()
  await expect(page).toHaveURL(/\/student\/upload/)
  await expect(page.getByRole("heading", { name: /Nộp đơn mới/i })).toBeVisible()

  // ── Step 5: Select doc type & attach file ───────────────────
  await page.getByRole("combobox").click()
  await page.waitForSelector('[role="option"]', { timeout: 5_000 })
  await page.getByRole("option", { name: /Don xin chung nhan/i }).first().click()

  const [fileChooser] = await Promise.all([
    page.waitForEvent("filechooser"),
    page.locator('input[type="file"]').click({ force: true }),
  ])
  await fileChooser.setFiles(tmpPdfPath)
  await expect(page.getByText("e2e_full_flow.pdf")).toBeVisible({ timeout: 5_000 })

  // ── Step 6: Submit → redirect to detail ─────────────────────
  await page.getByRole("button", { name: /Nộp hồ sơ/i }).click()
  await page.waitForURL(/\/student\/documents\/\d+/, { timeout: 25_000 })
  expect(page.url()).toMatch(/\/student\/documents\/\d+/)

  // ── Step 7: Timeline shows PENDING_AI ───────────────────────
  await page.waitForLoadState("networkidle")
  await expect(
    page.getByText(/PENDING_AI|He thong AI|Bước 1/i).first()
  ).toBeVisible({ timeout: 15_000 })

  // ── Step 8: Polling — status still visible after 5 s ────────
  await page.waitForTimeout(5_000)
  await expect(
    page.getByText(/PENDING_AI|He thong AI|Bước/i).first()
  ).toBeVisible({ timeout: 10_000 })

  // ── Step 9: Back to dashboard — no fatal error ───────────────
  await page.goto("/student/documents")
  await page.waitForLoadState("networkidle")
  await expect(page.getByRole("heading", { name: /Hồ sơ của tôi/i })).toBeVisible()
  await expect(page.getByText(/Không thể tải danh sách/i)).not.toBeVisible()
})
