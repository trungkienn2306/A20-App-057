/**
 * Token storage utilities — thin wrapper around sessionStorage.
 *
 * Uses sessionStorage (not localStorage) so tokens are cleared when the
 * browser tab closes — appropriate for a university staff workflow tool.
 *
 * Dev 1 owns login/refresh flows; this module exposes the primitives
 * so both Dev 1 (auth pages) and Dev 2 (api-client) can share one source
 * of truth without coupling.
 *
 * Rules:
 * - NEVER store tokens in module-level variables (SSR breaks)
 * - Guard all sessionStorage calls for SSR compatibility
 */

import type { UserContext } from "@/types";

const ACCESS_TOKEN_KEY = "acwf_access_token";
const REFRESH_TOKEN_KEY = "acwf_refresh_token";
const USER_CONTEXT_KEY = "acwf_user_ctx";

// ── Guards ────────────────────────────────────────────────────────────────────

function isBrowser(): boolean {
  return typeof window !== "undefined";
}

// ── Access token ──────────────────────────────────────────────────────────────

export function getAccessToken(): string | null {
  if (!isBrowser()) return null;
  return sessionStorage.getItem(ACCESS_TOKEN_KEY);
}

export function setAccessToken(token: string): void {
  if (!isBrowser()) return;
  sessionStorage.setItem(ACCESS_TOKEN_KEY, token);
}

// ── Refresh token ────────────────────────────────────────────────────────────

export function getRefreshToken(): string | null {
  if (!isBrowser()) return null;
  return sessionStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setRefreshToken(token: string): void {
  if (!isBrowser()) return;
  sessionStorage.setItem(REFRESH_TOKEN_KEY, token);
}

export function setTokens(accessToken: string, refreshToken: string): void {
  setAccessToken(accessToken);
  setRefreshToken(refreshToken);
}

// ── User context ──────────────────────────────────────────────────────────────

const VALID_ROLES = ["ADMIN", "STAFF", "APPROVER", "STUDENT"] as const;

/** Runtime shape validation — prevents XSS/tampered sessionStorage from escalating role in UI. */
function isValidUserContext(v: unknown): v is UserContext {
  if (typeof v !== "object" || v === null) return false;
  const u = v as Record<string, unknown>;
  return (
    typeof u.id === "string" &&
    typeof u.email === "string" &&
    VALID_ROLES.includes(u.role as (typeof VALID_ROLES)[number])
  );
}

export function getUserContext(): UserContext | null {
  if (!isBrowser()) return null;
  const raw = sessionStorage.getItem(USER_CONTEXT_KEY);
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    return isValidUserContext(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export function setUserContext(ctx: UserContext): void {
  if (!isBrowser()) return;
  sessionStorage.setItem(USER_CONTEXT_KEY, JSON.stringify(ctx));
}

// ── Logout helpers ────────────────────────────────────────────────────────────

export function clearTokens(): void {
  if (!isBrowser()) return;
  sessionStorage.removeItem(ACCESS_TOKEN_KEY);
  sessionStorage.removeItem(REFRESH_TOKEN_KEY);
  sessionStorage.removeItem(USER_CONTEXT_KEY);
}

/** Alias for clearTokens — used by components that prefer semantic naming. */
export const clearUserContext = clearTokens;

// ── Role helpers ──────────────────────────────────────────────────────────────

export function isAdmin(): boolean {
  return getUserContext()?.role === "ADMIN";
}

export function isStaffOrAbove(): boolean {
  const role = getUserContext()?.role;
  return role === "STAFF" || role === "APPROVER" || role === "ADMIN";
}

export function isStudent(): boolean {
  return getUserContext()?.role === "STUDENT";
}
