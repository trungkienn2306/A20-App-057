import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { ChatMessage } from "../ChatMessage";
import type { ChatBubble } from "../useChatWebSocket";

function makeMessage(overrides: Partial<ChatBubble> = {}): ChatBubble {
  return {
    id: "m1",
    role: "assistant",
    content: "Hello!",
    ...overrides,
  };
}

describe("ChatMessage", () => {
  it("renders assistant message content", () => {
    render(<ChatMessage message={makeMessage()} />);
    expect(screen.getByText("Hello!")).toBeInTheDocument();
  });

  it("renders assistant markdown content", () => {
    render(<ChatMessage message={makeMessage({ content: "**Bold**\n- item" })} />);
    expect(screen.getByText("Bold", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByText("item")).toBeInTheDocument();
    expect(screen.queryByText("**Bold**")).not.toBeInTheDocument();
  });

  it("renders user message right-aligned", () => {
    const { container } = render(
      <ChatMessage message={makeMessage({ role: "user", content: "question" })} />,
    );
    expect(screen.getByText("question")).toBeInTheDocument();
    expect(container.firstChild).toHaveClass("justify-end");
  });

  it("renders streaming placeholder when no content yet", () => {
    const { container } = render(
      <ChatMessage message={makeMessage({ content: "", streaming: true })} />,
    );
    expect(container.querySelector("span.opacity-60")).not.toBeNull();
  });

  it("shows streaming dot indicator while content streams", () => {
    const { container } = render(
      <ChatMessage message={makeMessage({ content: "Typing", streaming: true })} />,
    );
    expect(container.querySelector("span.animate-pulse")).not.toBeNull();
  });
});
