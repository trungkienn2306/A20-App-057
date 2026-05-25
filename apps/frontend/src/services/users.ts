/**
 * User management service — Admin CRUD for staff/approver accounts.
 *
 * Endpoints:
 *   GET    /api/v1/admin/users            → paginated user list
 *   POST   /api/v1/admin/users            → create new user
 *   PUT    /api/v1/admin/users/:id        → update user (name, role, dept_id, status)
 *
 * All require ADMIN role — Bearer token injected by apiClient interceptor.
 */

import { apiClient } from "@/lib/api-client";
import type { UUID, UserRole, ISODateString, PaginatedResponse } from "@/types";

const BASE = "/api/v1/admin/users";

// ── Types ──────────────────────────────────────────────────────────────────────

export interface UserRead {
  id: UUID;
  email: string;
  full_name: string;
  role: UserRole;
  dept_id: UUID | null;
  dept_name?: string | null;   // populated by backend via JOIN
  student_id?: string | null;  // only for STUDENT role
  status: "ACTIVE" | "INACTIVE" | "SUSPENDED";
  created_at: ISODateString;
  last_login_at: ISODateString | null;
}

export interface UserCreate {
  email: string;
  full_name: string;
  password: string;
  role: UserRole;
  dept_id?: UUID | null;
  student_id?: string | null;
}

export interface UserUpdate {
  full_name?: string;
  role?: UserRole;
  dept_id?: UUID | null;
  student_id?: string | null;
  status?: "ACTIVE" | "INACTIVE" | "SUSPENDED";
}

export interface UserListParams {
  page?: number;
  size?: number;
  role?: UserRole;
  dept_id?: UUID;
}

// ── Service functions ──────────────────────────────────────────────────────────

/**
 * List all users with optional role/dept filter.
 * Unwraps both array and PaginatedResponse shapes for backwards compat.
 */
export async function fetchUsers(
  params: UserListParams = {}
): Promise<PaginatedResponse<UserRead>> {
  const res = await apiClient.get<PaginatedResponse<UserRead> | UserRead[]>(BASE, {
    params,
  });
  const data = res.data as unknown;
  if (Array.isArray(data)) {
    return { items: data, total: data.length, page: 1, size: data.length, pages: 1 };
  }
  return data as PaginatedResponse<UserRead>;
}

/** Create a new user account (STAFF / APPROVER / ADMIN / STUDENT). */
export async function createUser(payload: UserCreate): Promise<UserRead> {
  const res = await apiClient.post<UserRead>(BASE, payload);
  return res.data;
}

/** Update user details — role change automatically triggers dept_id requirement. */
export async function updateUser(
  id: UUID,
  payload: UserUpdate
): Promise<UserRead> {
  const res = await apiClient.put<UserRead>(`${BASE}/${id}`, payload);
  return res.data;
}

/**
 * Deactivate a user (soft delete — sets status = INACTIVE via PUT).
 * Backend has no DELETE endpoint for users.
 */
export async function deleteUser(id: UUID): Promise<UserRead> {
  const res = await apiClient.put<UserRead>(`${BASE}/${id}`, {
    status: "INACTIVE",
  });
  return res.data;
}

/** Reset password — admin initiates, user receives email. */
export async function resetUserPassword(id: UUID): Promise<{ message: string }> {
  const res = await apiClient.post<{ message: string }>(`${BASE}/${id}/reset-password`);
  return res.data;
}
