/**
 * Unit tests for FormField component.
 * Verifies label, required asterisk, error message, and hint rendering.
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { FormField } from "@/components/ui/FormField";

describe("FormField", () => {
  it("renders the label text", () => {
    render(
      <FormField label="Department Name">
        <input />
      </FormField>,
    );
    expect(screen.getByText("Department Name")).toBeInTheDocument();
  });

  it("renders required asterisk when required=true", () => {
    render(
      <FormField label="Code" required>
        <input />
      </FormField>,
    );
    expect(screen.getByText("*")).toBeInTheDocument();
  });

  it("does not render asterisk when required is omitted", () => {
    render(
      <FormField label="Optional">
        <input />
      </FormField>,
    );
    expect(screen.queryByText("*")).not.toBeInTheDocument();
  });

  it("renders error message with role=alert", () => {
    render(
      <FormField label="Name" error="This field is required">
        <input />
      </FormField>,
    );
    const alert = screen.getByRole("alert");
    expect(alert).toBeInTheDocument();
    expect(alert).toHaveTextContent("This field is required");
  });

  it("renders hint text when no error", () => {
    render(
      <FormField label="Code" hint="Use uppercase letters only">
        <input />
      </FormField>,
    );
    expect(screen.getByText("Use uppercase letters only")).toBeInTheDocument();
  });

  it("suppresses hint when error is present", () => {
    render(
      <FormField label="Code" hint="Use uppercase" error="Invalid format">
        <input />
      </FormField>,
    );
    // Hint should NOT be visible when error is shown
    expect(screen.queryByText("Use uppercase")).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Invalid format");
  });

  it("renders children inside the field", () => {
    render(
      <FormField label="Text">
        <input placeholder="enter value" />
      </FormField>,
    );
    expect(screen.getByPlaceholderText("enter value")).toBeInTheDocument();
  });
});
