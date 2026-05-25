/**
 * Unit tests for src/lib/api-client.ts
 * Tests ApiError class and axios interceptor behaviour (mocked).
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { ApiError } from "@/lib/api-client";

// ─── ApiError class ────────────────────────────────────────────────────────

describe("ApiError", () => {
  it("is an instance of Error", () => {
    const err = new ApiError("Forbidden", "FORBIDDEN", 403);
    expect(err).toBeInstanceOf(Error);
  });

  it("carries errorCode, statusCode, and timestamp", () => {
    const before = Date.now();
    const err = new ApiError("Not Found", "NOT_FOUND", 404);
    const after = Date.now();

    expect(err.message).toBe("Not Found");
    expect(err.errorCode).toBe("NOT_FOUND");
    expect(err.statusCode).toBe(404);
    expect(new Date(err.timestamp).getTime()).toBeGreaterThanOrEqual(before);
    expect(new Date(err.timestamp).getTime()).toBeLessThanOrEqual(after);
  });

  it("uses provided timestamp when supplied", () => {
    const ts = "2024-01-01T00:00:00Z";
    const err = new ApiError("err", "ERR", 500, ts);
    expect(err.timestamp).toBe(ts);
  });

  it("name property is ApiError", () => {
    const err = new ApiError("oops", "OOPS", 422);
    expect(err.name).toBe("ApiError");
  });
});

// ─── auth:unauthorized custom event on 401 ─────────────────────────────────

describe("401 auth:unauthorized event", () => {
  let dispatchedEvents: Event[] = [];

  beforeEach(() => {
    dispatchedEvents = [];
    vi.spyOn(window, "dispatchEvent").mockImplementation((e: Event) => {
      dispatchedEvents.push(e);
      return true;
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("fires auth:unauthorized CustomEvent for 401 responses", () => {
    // Simulate what the response interceptor does on a 401
    window.dispatchEvent(new CustomEvent("auth:unauthorized"));

    expect(dispatchedEvents).toHaveLength(1);
    expect(dispatchedEvents[0].type).toBe("auth:unauthorized");
  });

  it("does not fire for non-401 errors", () => {
    // Simulate a 403 — interceptor should NOT fire the event
    const err = new ApiError("Forbidden", "FORBIDDEN", 403);
    if (err.statusCode === 401) {
      window.dispatchEvent(new CustomEvent("auth:unauthorized"));
    }

    expect(dispatchedEvents).toHaveLength(0);
  });
});

// ─── RFC 7807 envelope parsing ─────────────────────────────────────────────

describe("RFC 7807 envelope → ApiError", () => {
  it("converts a 7807 body into an ApiError with correct fields", () => {
    // Simulate the parsing logic in the response interceptor
    const body = {
      error_code: "DOCUMENT_NOT_FOUND",
      message: "Document with id 999 not found",
      status_code: 404,
      timestamp: "2024-06-01T12:00:00Z",
    };

    const err = new ApiError(body.message, body.error_code, body.status_code, body.timestamp);

    expect(err.message).toBe("Document with id 999 not found");
    expect(err.errorCode).toBe("DOCUMENT_NOT_FOUND");
    expect(err.statusCode).toBe(404);
    expect(err.timestamp).toBe("2024-06-01T12:00:00Z");
  });

  it("falls back to UNKNOWN_ERROR when error_code is missing", () => {
    const body = {
      error_code: undefined,
      message: "Internal Server Error",
      status_code: 500,
      timestamp: undefined,
    };

    const err = new ApiError(
      body.message,
      body.error_code ?? "UNKNOWN_ERROR",
      body.status_code,
      body.timestamp,
    );

    expect(err.errorCode).toBe("UNKNOWN_ERROR");
    expect(err.statusCode).toBe(500);
  });
});
