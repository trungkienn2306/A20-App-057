/**
 * Unit tests for src/lib/auth.ts — token storage and role helpers.
 * Uses jsdom sessionStorage (available via vitest jsdom environment).
 */

import { describe, it, expect, beforeEach } from "vitest";
import {
  getAccessToken,
  setAccessToken,
  getUserContext,
  setUserContext,
  clearTokens,
  isAdmin,
  isStaffOrAbove,
  isStudent,
} from "@/lib/auth";
import type { UserContext } from "@/types";

// Use crypto.randomUUID() — available in Node 14.17+ and all modern browsers
const uuidv4 = () => crypto.randomUUID();

describe("auth token helpers", () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  it("getAccessToken returns null when nothing stored", () => {
    expect(getAccessToken()).toBeNull();
  });

  it("setAccessToken then getAccessToken returns the token", () => {
    setAccessToken("my-jwt-token");
    expect(getAccessToken()).toBe("my-jwt-token");
  });

  it("clearTokens removes both token and user context", () => {
    setAccessToken("tok");
    const ctx: UserContext = {
      id: uuidv4(),
      role: "ADMIN",
      dept_id: null,
      email: "a@b.c",
    };
    setUserContext(ctx);

    clearTokens();

    expect(getAccessToken()).toBeNull();
    expect(getUserContext()).toBeNull();
  });
});

describe("getUserContext", () => {
  beforeEach(() => sessionStorage.clear());

  it("returns null when nothing stored", () => {
    expect(getUserContext()).toBeNull();
  });

  it("round-trips UserContext correctly", () => {
    const ctx: UserContext = {
      id: uuidv4(),
      role: "STAFF",
      dept_id: uuidv4(),
      email: "staff@test.com",
    };
    setUserContext(ctx);
    const retrieved = getUserContext();
    expect(retrieved?.role).toBe("STAFF");
    expect(retrieved?.email).toBe("staff@test.com");
  });

  it("returns null when stored value is invalid JSON", () => {
    sessionStorage.setItem("acwf_user_ctx", "NOT_JSON{{{");
    expect(getUserContext()).toBeNull();
  });
});

describe("role helpers", () => {
  beforeEach(() => sessionStorage.clear());

  it("isAdmin returns true for ADMIN role", () => {
    setUserContext({ id: uuidv4(), role: "ADMIN", dept_id: null, email: "a@b.c" });
    expect(isAdmin()).toBe(true);
  });

  it("isAdmin returns false for STAFF", () => {
    setUserContext({ id: uuidv4(), role: "STAFF", dept_id: uuidv4(), email: "s@b.c" });
    expect(isAdmin()).toBe(false);
  });

  it("isStaffOrAbove returns true for STAFF, APPROVER, ADMIN", () => {
    for (const role of ["STAFF", "APPROVER", "ADMIN"] as const) {
      sessionStorage.clear();
      setUserContext({ id: uuidv4(), role, dept_id: uuidv4(), email: "x@b.c" });
      expect(isStaffOrAbove()).toBe(true);
    }
  });

  it("isStaffOrAbove returns false for STUDENT", () => {
    setUserContext({ id: uuidv4(), role: "STUDENT", dept_id: null, email: "st@b.c" });
    expect(isStaffOrAbove()).toBe(false);
  });

  it("isStudent returns true for STUDENT only", () => {
    setUserContext({ id: uuidv4(), role: "STUDENT", dept_id: null, email: "st@b.c" });
    expect(isStudent()).toBe(true);
    expect(isAdmin()).toBe(false);
  });
});
