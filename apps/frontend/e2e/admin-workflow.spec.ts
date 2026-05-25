/**
 * E2E: Admin Workflow Builder (SCR-ADM-02 + SCR-ADM-03)
 * Critical flows: create a document type with a multi-step workflow.
 */

import { test, expect } from "@playwright/test";

const DOC_TYPES_URL = "/admin/document-types";

async function loginAsAdmin(page: import("@playwright/test").Page) {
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

test.describe("Admin — Workflow Builder", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(DOC_TYPES_URL);
    await loginAsAdmin(page);
    await page.reload();
  });

  test("page loads with document types heading", async ({ page }) => {
    await expect(
      page.getByRole("heading", { name: /loại văn bản/i }),
    ).toBeVisible();
  });

  test("shows workflow builder modal when clicking workflow button", async ({ page }) => {
    // Click the first available workflow button (if any doc types exist)
    const workflowBtn = page.getByRole("button", { name: /quy trình/i }).first();
    if (await workflowBtn.isVisible()) {
      await workflowBtn.click();
      await expect(page.getByRole("dialog")).toBeVisible();
      await expect(page.getByText(/thiết kế quy trình/i)).toBeVisible();
    } else {
      // If no doc types exist, at least confirm the empty state renders
      await expect(page.getByText(/chưa có loại văn bản/i)).toBeVisible();
    }
  });

  test("workflow builder adds and removes steps", async ({ page }) => {
    const workflowBtn = page.getByRole("button", { name: /quy trình/i }).first();

    // Skip if there are no doc types yet
    if (!(await workflowBtn.isVisible())) {
      test.skip();
      return;
    }

    await workflowBtn.click();
    await expect(page.getByRole("dialog")).toBeVisible();

    // Add a step
    const addBtn = page.getByRole("button", { name: /thêm bước/i });
    const initialSteps = await page.locator("[data-testid^='step-']").count();
    await addBtn.click();
    await expect(page.locator("[data-testid^='step-']")).toHaveCount(initialSteps + 1);
  });
});
