/**
 * E2E — Auth Flow
 * ================
 * Tests:
 *  1. Login page loads correctly
 *  2. Show error on wrong credentials
 *  3. Successful login redirects to student documents
 *  4. Shows validation when both fields empty (native browser OR app)
 */

import { test, expect } from "@playwright/test"
import { TEST_STUDENT } from "./helpers"

test.describe("Authentication", () => {
  // Each test gets a fresh browser context (no shared localStorage)
  test.use({ storageState: { cookies: [], origins: [] } })

  test("login page renders form correctly", async ({ page }) => {
    await page.goto("/login")
    await expect(page.getByLabel("Email")).toBeVisible()
    await expect(page.getByLabel("Mật khẩu")).toBeVisible()
    await expect(page.getByRole("button", { name: /Đăng nhập/i })).toBeVisible()
    // Brand heading
    await expect(page.getByText("The Digital Chancellor")).toBeVisible()
  })

  test("shows error message on wrong password", async ({ page }) => {
    await page.goto("/login")

    await page.getByLabel("Email").fill(TEST_STUDENT.email)
    await page.getByLabel("Mật khẩu").fill("WrongPassword999!")
    await page.getByRole("button", { name: /Đăng nhập/i }).click()

    // Error text rendered in the form
    await expect(
      page.getByText(/Email hoặc mật khẩu không đúng/i)
    ).toBeVisible({ timeout: 10_000 })

    // URL stays on /login
    expect(page.url()).toContain("/login")
  })

  test("successful login redirects to student documents", async ({ page }) => {
    await page.goto("/login")

    await page.getByLabel("Email").fill(TEST_STUDENT.email)
    await page.getByLabel("Mật khẩu").fill(TEST_STUDENT.password)

    await Promise.all([
      page.waitForURL(/\/student\/documents/, { timeout: 15_000 }),
      page.getByRole("button", { name: /Đăng nhập/i }).click(),
    ])

    await expect(page).toHaveURL(/\/student\/documents/)
    // Heading visible (use `first()` to avoid strict-mode multi-element violation)
    await expect(page.getByRole("heading", { name: /Hồ sơ của tôi/i })).toBeVisible()
  })

  test("stays on /login after failed login", async ({ page }) => {
    await page.goto("/login")
    await page.getByLabel("Email").fill("unknown@test.com")
    await page.getByLabel("Mật khẩu").fill("BadPass")
    await page.getByRole("button", { name: /Đăng nhập/i }).click()
    await page.waitForTimeout(3_000)
    expect(page.url()).toContain("/login")
  })
})
