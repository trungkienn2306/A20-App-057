import { chromium } from "@playwright/test";

const BASE_URL = "http://localhost:3000";

const DOC_TYPE_NGHI_HOC = "00000000-0000-0000-0001-000000000001";

const ACCOUNTS = {
  student: {
    email: "sv001@student.university.edu.vn",
    password: "Student@123456",
  },
  staff: {
    email: "staff.ctsv@university.edu.vn",
    password: "Staff@123456",
  },
  approver: {
    email: "approver.ctsv@university.edu.vn",
    password: "Approver@123456",
  },
};

async function login(page, account) {
  await page.goto(`${BASE_URL}/login`);
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Mật khẩu").fill(account.password);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
}

async function apiLogin(account) {
  const res = await fetch("http://localhost:8000/api/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: account.email,
      password: account.password,
    }),
  });
  if (!res.ok) {
    throw new Error(`API login failed for ${account.email}: ${res.status}`);
  }
  const data = await res.json();
  return data.access_token;
}

async function apiPostWithAuth(path, token, body = undefined) {
  const res = await fetch(`http://localhost:8000${path}`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`API ${path} failed: ${res.status} ${txt}`);
  }
  return res.json();
}

async function apiGetWithAuth(path, token) {
  const res = await fetch(`http://localhost:8000${path}`, {
    method: "GET",
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`API ${path} failed: ${res.status} ${txt}`);
  }
  return res.json();
}

async function run() {
  const browser = await chromium.launch({ headless: true });

  try {
    // 1) Student submits an E-Form document (skip AI upload queue)
    const studentCtx = await browser.newContext();
    const studentPage = await studentCtx.newPage();
    await login(studentPage, ACCOUNTS.student);
    await studentPage.waitForURL(/\/student\/documents/, { timeout: 20000 });
    await studentPage.goto(`${BASE_URL}/student/e-forms/${DOC_TYPE_NGHI_HOC}`);
    await studentPage.locator('input[name="0"]').fill("E2E test ly do nghi hoc");
    await studentPage.locator('input[name="1"]').fill("2 tuan");
    await studentPage.locator('input[name="2"]').fill("0901234567");
    await studentPage.getByRole("button", { name: /Nộp đơn|Nộp bổ sung/i }).click();
    await studentPage.waitForURL(/\/student\/documents/, { timeout: 30000 });
    await studentPage.waitForLoadState("networkidle");
    const studentToken = await apiLogin(ACCOUNTS.student);
    const myDocs = await apiGetWithAuth("/api/v1/documents/my", studentToken);
    const docId = myDocs?.items?.[0]?.id;
    if (!docId) throw new Error("Cannot resolve submitted document ID.");
    const shortId = docId.slice(0, 8).toUpperCase();
    await studentCtx.close();

    // 2) Staff handles first step (claim + VERIFIED)
    const staffToken = await apiLogin(ACCOUNTS.staff);
    await apiPostWithAuth(`/api/v1/documents/${docId}/claim`, staffToken);
    await apiPostWithAuth(`/api/v1/documents/${docId}/workflow-action`, staffToken, {
      action: "VERIFIED",
      comment: "E2E staff verified",
    });

    // 3) Approver handles final step (claim + APPROVED)
    const approverToken = await apiLogin(ACCOUNTS.approver);
    await apiPostWithAuth(`/api/v1/documents/${docId}/claim`, approverToken);
    await apiPostWithAuth(`/api/v1/documents/${docId}/workflow-action`, approverToken, {
      action: "APPROVED",
      comment: "E2E final approved",
    });

    // 4) Student verifies final result/notification-equivalent
    const studentCheckCtx = await browser.newContext();
    const studentCheckPage = await studentCheckCtx.newPage();
    await login(studentCheckPage, ACCOUNTS.student);
    await studentCheckPage.waitForURL(/\/student\/documents/, { timeout: 20000 });
    await studentCheckPage.goto(`${BASE_URL}/student/documents/${docId}`);
    await studentCheckPage.waitForLoadState("networkidle");

    const approvedBadge = studentCheckPage.getByText(/Đã duyệt|APPROVED_FINAL/i).first();
    await approvedBadge.waitFor({ timeout: 15000 });

    const historyHasApprover = await studentCheckPage
      .getByText(/Trưởng phòng|approver|APPROVED|VERIFIED/i)
      .first()
      .isVisible();

    if (!historyHasApprover) {
      throw new Error("Student detail does not show approval history update.");
    }

    console.log(
      JSON.stringify(
        {
          ok: true,
          docId,
          shortId,
          studentResult: "APPROVED_FINAL visible on student detail",
        },
        null,
        2,
      ),
    );
    await studentCheckCtx.close();
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
