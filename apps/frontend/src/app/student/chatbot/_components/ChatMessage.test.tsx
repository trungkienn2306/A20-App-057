import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { ChatMessage } from "./ChatMessage"
import type { Message } from "./useStudentChat"

function makeMessage(overrides: Partial<Message> = {}): Message {
  return {
    id: "assistant-1",
    role: "assistant",
    content: "",
    ...overrides,
  }
}

describe("Student ChatMessage", () => {
  it("shows progress text while assistant is waiting for first token", () => {
    render(
      <ChatMessage
        message={makeMessage({
          isStreaming: true,
          progress: "Đang tìm kiếm thông tin, đợi một chút...",
        })}
      />,
    )

    expect(screen.getByText("Đang tìm kiếm thông tin, đợi một chút...")).toBeInTheDocument()
  })

  it("shows progress badge while assistant content is streaming", () => {
    render(
      <ChatMessage
        message={makeMessage({
          content: "Nội dung đang sinh",
          isStreaming: true,
          progress: "Đang sinh câu trả lời...",
        })}
      />,
    )

    expect(screen.getByText("Nội dung đang sinh")).toBeInTheDocument()
    expect(screen.getByText("Đang sinh câu trả lời...")).toBeInTheDocument()
  })

  it("does not render assistant Markdown links as anchors", () => {
    render(
      <ChatMessage
        message={makeMessage({
          content: "- Hồ sơ: [xem hồ sơ](https://example.invalid)",
        })}
      />,
    )

    expect(screen.queryByRole("link")).not.toBeInTheDocument()
    expect(screen.getByTestId("student-chat-message-assistant")).toHaveTextContent("xem hồ sơ")
  })
})
