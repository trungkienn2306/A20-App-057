import { test, expect } from "@playwright/test"

import { loginAsStudent } from "./helpers"

test.describe("Student chatbot", () => {
  test("student can open the chatbot page from navigation and exchange a message", async ({
    page,
  }) => {
    await loginAsStudent(page)

    const chatbotLink = page.locator('a[href="/student/chatbot"]').first()
    await expect(chatbotLink).toBeVisible()
    await chatbotLink.click()
    await page.waitForURL(/\/student\/chatbot/, { timeout: 15_000 })

    await expect(page.getByTestId("student-chat-window")).toBeVisible()
    await expect(page.getByTestId("student-chat-status")).toContainText(/sẵn sàng/i, {
      timeout: 20_000,
    })

    const input = page.getByTestId("student-chat-input")
    await expect(input).toBeEnabled()
    await input.fill("Xin chào")
    await page.getByTestId("student-chat-send").click()

    await expect(page.getByTestId("student-chat-message-user").last()).toContainText(
      "Xin chào",
    )

    const assistantReply = page
      .getByTestId("student-chat-message-assistant")
      .filter({ hasText: /.+/ })
      .last()

    await expect(assistantReply).toBeVisible({ timeout: 30_000 })
    await expect(assistantReply).not.toContainText(/^Xin chào! Mình có thể giúp gì cho bạn\?$/)
  })
})
