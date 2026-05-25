/**
 * E2E: Staff Document Review (SCR-STF-02 + SCR-STF-03)
 * Critical flows: review panel renders, reject dialog validates mandatory comment.
 */

import { test, expect } from "@playwright/test";

async function loginAsStaff(page: import("@playwright/test").Page) {
  const res = await page.request.post("/api/v1/auth/login", {
    data: { email: "staff@test.local", password: "TestPass123!" },
  });
  if (res.ok()) {
    const { access_token } = await res.json();
    await page.evaluate((token: string) => {
      sessionStorage.setItem("acwf_token", token);
    }, access_token);
  }
}

/**
 * Try to navigate to a claimed document's review page.
 * Returns the document id if found, otherwise null (no documents claimed by this user).
 */
async function getClaimedDocumentId(
  page: import("@playwright/test").Page,
): Promise<string | null> {
  const res = await page.request.get("/api/v1/documents/staff/queue");
  if (!res.ok()) return null;

  const data = await res.json();
  // data is a list of GroupedDocumentList — find any doc claimed by this user
  for (const group of data) {
    for (const doc of group.documents ?? []) {
      if (doc.is_claimed_by_me) {
        return doc.id;
      }
    }
  }
  return null;
}

test.describe("Staff Document Review", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/staff/dashboard");
    await loginAsStaff(page);
  });

  test("review page renders heading and both panels", async ({ page }) => {
    const docId = await getClaimedDocumentId(page);
    if (!docId) {
      test.skip();
      return;
    }

    await page.goto(`/staff/documents/${docId}`);
    await page.waitForLoadState("networkidle");

    // Left panel: document info
    await expect(page.getByText(/thông tin văn bản/i)).toBeVisible();
    // Right panel: workflow action
    await expect(page.getByText(/hành động/i)).toBeVisible();
  });

  test("approve button calls workflow advance API", async ({ page }) => {
    const docId = await getClaimedDocumentId(page);
    if (!docId) {
      test.skip();
      return;
    }

    let workflowCalled = false;
    await page.route(`**/api/v1/documents/${docId}/workflow`, (route) => {
      workflowCalled = true;
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ message: "ok" }),
      });
    });

    await page.goto(`/staff/documents/${docId}`);
    await page.waitForLoadState("networkidle");

    const approveBtn = page.getByRole("button", { name: /duyệt|approve/i });
    if (await approveBtn.isVisible()) {
      await approveBtn.click();
      await expect
        .poll(() => workflowCalled, { timeout: 5_000 })
        .toBe(true);
    }
  });

  test("reject dialog — shows error when comment is too short", async ({ page }) => {
    const docId = await getClaimedDocumentId(page);
    if (!docId) {
      test.skip();
      return;
    }

    await page.goto(`/staff/documents/${docId}`);
    await page.waitForLoadState("networkidle");

    // Open reject dialog
    const rejectBtn = page.getByRole("button", { name: /từ chối|reject/i });
    if (!(await rejectBtn.isVisible())) {
      test.skip();
      return;
    }

    await rejectBtn.click();
    await expect(page.getByRole("dialog")).toBeVisible();

    // Try to submit without a comment
    await page.getByRole("button", { name: /xác nhận từ chối/i }).click();

    // Validation error — comment is required (min 10 chars)
    await expect(
      page.getByText(/lý do từ chối.*ký tự|nhập lý do/i),
    ).toBeVisible({ timeout: 5_000 });
  });

  test("reject dialog — submits when comment has ≥10 characters", async ({ page }) => {
    const docId = await getClaimedDocumentId(page);
    if (!docId) {
      test.skip();
      return;
    }

    let rejectionCalled = false;
    await page.route(`**/api/v1/documents/${docId}/workflow`, (route) => {
      rejectionCalled = true;
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ message: "rejected" }),
      });
    });

    await page.goto(`/staff/documents/${docId}`);
    await page.waitForLoadState("networkidle");

    const rejectBtn = page.getByRole("button", { name: /từ chối|reject/i });
    if (!(await rejectBtn.isVisible())) {
      test.skip();
      return;
    }

    await rejectBtn.click();
    await expect(page.getByRole("dialog")).toBeVisible();

    // Fill in a valid comment (≥10 chars)
    const textarea = page.getByRole("textbox");
    await textarea.fill("Hồ sơ thiếu giấy tờ xác nhận cần thiết.");

    await page.getByRole("button", { name: /xác nhận từ chối/i }).click();

    await expect
      .poll(() => rejectionCalled, { timeout: 5_000 })
      .toBe(true);
  });

  test("approval history panel is visible on review page", async ({ page }) => {
    const docId = await getClaimedDocumentId(page);
    if (!docId) {
      test.skip();
      return;
    }

    await page.goto(`/staff/documents/${docId}`);
    await page.waitForLoadState("networkidle");

    await expect(page.getByText(/lịch sử duyệt/i)).toBeVisible();
  });
});
