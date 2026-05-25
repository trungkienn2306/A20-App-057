/**
 * E2E: Admin Department Management (SCR-ADM-01)
 * Critical flows: create, edit, and delete a department.
 *
 * Prerequisites: dev server running, test user with ADMIN role signed in.
 * These tests use a shared auth state set up via `storageState` (configured
 * globally) or by logging in via the API before each test.
 */

import { test, expect } from "@playwright/test";

const ADMIN_DEPT_URL = "/admin/departments";

// ─── helpers ──────────────────────────────────────────────────────────────────

async function loginAsAdmin(page: import("@playwright/test").Page) {
  // For E2E we hit the backend auth endpoint directly then store the token
  const res = await page.request.post("/api/v1/auth/login", {
    data: { email: "admin@test.local", password: "TestPass123!" },
  });
  if (res.ok()) {
    const { access_token } = await res.json();
    await page.evaluate((token: string) => {
      sessionStorage.setItem("acwf_token", token);
    }, access_token);
  }
}

// ─── tests ────────────────────────────────────────────────────────────────────

test.describe("Admin — Department CRUD", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(ADMIN_DEPT_URL);
    await loginAsAdmin(page);
    await page.reload();
  });

  test("page loads with department list heading", async ({ page }) => {
    await expect(page.getByRole("heading", { name: /quản lý phòng ban/i })).toBeVisible();
  });

  test("opens create modal when clicking 'Thêm mới'", async ({ page }) => {
    await page.getByRole("button", { name: /thêm mới/i }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page.getByText("Thêm phòng ban mới")).toBeVisible();
  });

  test("shows validation error when submitting empty form", async ({ page }) => {
    await page.getByRole("button", { name: /thêm mới/i }).click();
    await page.getByRole("button", { name: /tạo mới/i }).click();
    await expect(page.getByText(/tên phòng ban không được để trống/i)).toBeVisible();
  });

  test("creates a department successfully", async ({ page }) => {
    const uniqueCode = `E2E_${Date.now()}`;

    await page.getByRole("button", { name: /thêm mới/i }).click();

    await page.getByPlaceholder(/phong công tác sinh viên/i).fill("E2E Test Department");
    await page.getByPlaceholder(/phong_ctsv/i).fill(uniqueCode);

    await page.getByRole("button", { name: /tạo mới/i }).click();

    // Dialog should close and success toast should appear
    await expect(page.getByRole("dialog")).not.toBeVisible({ timeout: 5_000 });
    await expect(page.getByText(/tạo thành công/i)).toBeVisible({ timeout: 5_000 });

    // New department appears in the table
    await expect(page.getByText("E2E Test Department")).toBeVisible();
  });

  test("closes modal when cancel is clicked", async ({ page }) => {
    await page.getByRole("button", { name: /thêm mới/i }).click();
    await expect(page.getByRole("dialog")).toBeVisible();

    await page.getByRole("button", { name: /hủy/i }).click();
    await expect(page.getByRole("dialog")).not.toBeVisible();
  });
});
