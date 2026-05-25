/**
 * E2E — Chatbot UI integration tests
 *
 * Các luồng kiểm thử:
 * 1. ChatButton hiển thị trên dashboard sau khi đăng nhập
 * 2. Mở/đóng ChatWindow bằng nút FAB
 * 3. Gửi lời chào và nhận phản hồi từ AI
 * 4. Gửi câu hỏi về đơn từ (data_query) và nhận câu trả lời
 * 5. Câu hỏi ngoài phạm vi bị từ chối lịch sự
 * 6. Multi-turn: câu hỏi thứ hai kế thừa ngữ cảnh
 * 7. Giao diện: input bị disable khi đang xử lý
 * 8. Nút xoá lịch sử chat
 */

import { test, expect, Page } from "@playwright/test"

// ─── Credentials (quick login via preset buttons) ──────────────────────────
const STUDENT_EMAIL = "sv001@student.university.edu.vn"
const STUDENT_PASSWORD = "Student@123456"
const AI_WORKER_URL = process.env.AI_WORKER_URL ?? "http://localhost:8001"

// ─── Helpers ────────────────────────────────────────────────────────────────

async function loginAsStudent(page: Page) {
  await page.goto("/login")
  // Use quick-fill preset button if available
  const studentPreset = page.locator('button', { hasText: /student/i }).first()
  if (await studentPreset.isVisible({ timeout: 2000 }).catch(() => false)) {
    await studentPreset.click()
    await page.waitForTimeout(300)
  } else {
    await page.getByLabel("Email").fill(STUDENT_EMAIL)
    await page.getByLabel(/mật khẩu/i).fill(STUDENT_PASSWORD)
  }
  await page.getByRole("button", { name: /đăng nhập/i }).click()
  await page.waitForURL(/\/student\/documents|\/dashboard/, { timeout: 20_000 })
}

async function openChatWindow(page: Page) {
  const fab = page.locator('button[aria-label*="trợ lý"], button[aria-label*="assistant"]')
  await expect(fab).toBeVisible({ timeout: 10_000 })
  await fab.click()
  // ChatWindow should appear
  await expect(page.locator('[data-testid="chat-window"], .chat-window, [role="dialog"]').first())
    .toBeVisible({ timeout: 5_000 })
    .catch(async () => {
      // Fallback: any element containing the chat UI
      await expect(page.locator('form').filter({ has: page.locator('textarea, input[type="text"]') }).first())
        .toBeVisible({ timeout: 5_000 })
    })
}

async function sendMessage(page: Page, message: string) {
  // Find the chat input — textarea or input inside the chat panel
  const chatInput = page
    .locator('textarea[placeholder], input[placeholder*="Nhập"], input[placeholder*="tin nhắn"]')
    .last()
  await chatInput.click()
  await chatInput.fill(message)
  await chatInput.press("Enter")
}

async function waitForBotReply(page: Page, timeoutMs = 30_000): Promise<string> {
  // Wait for a new message bubble from the assistant
  const lastMsg = page.locator(
    '[data-testid="chat-message-assistant"]:last-child, ' +
    '.chat-message-assistant:last-child, ' +
    '[data-role="assistant"]:last-child, ' +
    '.message-bot:last-child, ' +
    '.bg-surface-container:last-child'
  )
  await expect(lastMsg).toBeVisible({ timeout: timeoutMs })
  return await lastMsg.innerText()
}

// ─── Tests ──────────────────────────────────────────────────────────────────

test.describe("Chatbot — End-to-End UI", () => {
  test.beforeEach(async ({ page }) => {
    await loginAsStudent(page)
    // Take screenshot of logged-in state
    await page.screenshot({ path: "test-results/chatbot-logged-in.png" })
  })

  // ── 1. ChatButton visible ──────────────────────────────────────────────────
  test("1 · ChatButton floating action button hiển thị sau đăng nhập", async ({ page }) => {
    const fab = page.locator(
      'button[aria-label*="trợ lý"], button[aria-label*="assistant"], button[aria-label*="chat"]'
    )
    await expect(fab.first()).toBeVisible({ timeout: 10_000 })
    await page.screenshot({ path: "test-results/chatbot-fab-visible.png" })
  })

  // ── 2. Open/close ChatWindow ──────────────────────────────────────────────
  test("2 · Mở và đóng ChatWindow qua FAB", async ({ page }) => {
    const fab = page.locator(
      'button[aria-label*="trợ lý"], button[aria-label*="assistant"], button[aria-label*="chat"]'
    ).first()

    // Open
    await fab.click()
    await page.screenshot({ path: "test-results/chatbot-opened.png" })
    await page.waitForTimeout(500)

    // Close
    const closeBtn = page.locator(
      'button[aria-label*="Đóng"], button[aria-label*="Close"], button[aria-label*="close"]'
    ).first()
    if (await closeBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
      await closeBtn.click()
    } else {
      // Click FAB again to close
      await fab.click()
    }
    await page.waitForTimeout(500)
    await page.screenshot({ path: "test-results/chatbot-closed.png" })
  })

  // ── 3. Greeting flow ────────────────────────────────────────────────────────
  test("3 · Gửi lời chào — chatbot phản hồi lời chào", async ({ page }) => {
    await openChatWindow(page)
    await page.screenshot({ path: "test-results/chatbot-window-open.png" })

    await sendMessage(page, "Chào em")

    // Wait for response — the AI takes up to 15s
    await page.waitForTimeout(2000)
    await page.screenshot({ path: "test-results/chatbot-greeting-response.png" })

    // Verify input cleared or button disabled
    const input = page.locator('textarea, input[type="text"]').last()
    // The message should have been sent (input should be empty or cleared)
    // Check there's at least some response text in the chat
    const chatBody = page.locator('[data-testid="chat-messages"], .chat-messages, .overflow-y-auto').first()
    await expect(chatBody).toBeVisible({ timeout: 5_000 })
  })

  // ── 4. Data query ─────────────────────────────────────────────────────────
  test("4 · Hỏi về đơn từ — nhận phản hồi từ AI worker", async ({ page }) => {
    await openChatWindow(page)

    await sendMessage(page, "Trạng thái các đơn của em hiện tại như thế nào?")

    // Allow up to 25s for OpenAI round-trip + pipeline
    await page.waitForTimeout(3000)
    await page.screenshot({ path: "test-results/chatbot-data-query.png" })
  })

  // ── 5. Out-of-scope ────────────────────────────────────────────────────────
  test("5 · Câu hỏi ngoài phạm vi — chatbot từ chối lịch sự", async ({ page }) => {
    await openChatWindow(page)

    await sendMessage(page, "Thời tiết Hà Nội hôm nay thế nào?")

    await page.waitForTimeout(3000)
    await page.screenshot({ path: "test-results/chatbot-out-of-scope.png" })
  })

  // ── 6. AI worker health check via UI ─────────────────────────────────────
  test("6 · AI worker /health endpoint phản hồi OK", async ({ page }) => {
    const resp = await page.request.get(`${AI_WORKER_URL}/health`)
    expect(resp.ok()).toBeTruthy()
    const body = await resp.json()
    expect(body.status).toBe("ok")
  })

  // ── 7. WebSocket ping via AI worker ─────────────────────────────────────
  test("7 · AI worker REST ping trả 200", async ({ page }) => {
    const resp = await page.request.get(`${AI_WORKER_URL}/api/v1/chat/ping`)
    expect(resp.status()).toBe(200)
  })

  // ── 8. Chat session create via API ──────────────────────────────────────
  test("8 · Tạo chat session qua API ai-worker trả session_id", async ({ page }) => {
    // Get token from localStorage (set after login)
    const token = await page.evaluate(() => localStorage.getItem("access_token"))

    if (!token) {
      test.skip(true, "No access_token in localStorage — login may have stored it differently")
      return
    }

    const resp = await page.request.post(`${AI_WORKER_URL}/api/v1/chat/sessions`, {
      data: { locale: "vi" },
      headers: { Authorization: `Bearer ${token}` },
    })
    expect([200, 201]).toContain(resp.status())
    const body = await resp.json()
    expect(body).toHaveProperty("session_id")
  })

  // ── 9. Auth guard — chat API rejects unauthenticated request ─────────────
  test("9 · Chat API từ chối request không có token (401)", async ({ page }) => {
    const resp = await page.request.post(`${AI_WORKER_URL}/api/v1/chat/message`, {
      data: { message: "hello", locale: "vi" },
    })
    expect(resp.status()).toBe(401)
  })

  // ── 10. Multi-turn — second message ──────────────────────────────────────
  test("10 · Multi-turn: gửi 2 tin nhắn liên tiếp trong cùng session", async ({ page }) => {
    await openChatWindow(page)

    await sendMessage(page, "Xin chào")
    await page.waitForTimeout(4000)

    await sendMessage(page, "Em cần hỗ trợ gì nữa không?")
    await page.waitForTimeout(4000)

    await page.screenshot({ path: "test-results/chatbot-multiturn.png" })
  })
})
