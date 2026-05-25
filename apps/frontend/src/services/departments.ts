/**
 * API service functions for Department endpoints.
 * All functions use the shared apiClient — Bearer token is injected automatically.
 *
 * Endpoints:
 *   Admin (ADMIN only): POST/PUT/DELETE /api/v1/admin/departments
 *   Public (no auth):   GET /api/v1/departments
 */

import { apiClient } from "@/lib/api-client";
import type {
  DepartmentRead,
  DepartmentCreate,
  DepartmentUpdate,
  DepartmentListParams,
  PaginatedResponse,
} from "@/types";

const ADMIN_BASE = "/api/v1/admin/departments";
const PUBLIC_BASE = "/api/v1/departments";

export async function fetchDepartments(
  params?: DepartmentListParams,
): Promise<DepartmentRead[]> {
  // Backend trả PaginatedResponse<DepartmentRead> — unwrap .items thành array
  const res = await apiClient.get<PaginatedResponse<DepartmentRead>>(PUBLIC_BASE, { params });
  return res.data.items ?? [];
}

export async function fetchDepartmentById(id: string): Promise<DepartmentRead> {
  // Public GET by ID — no admin auth required
  const res = await apiClient.get<DepartmentRead>(`${PUBLIC_BASE}/${id}`);
  return res.data;
}

export async function createDepartment(
  data: DepartmentCreate,
): Promise<DepartmentRead> {
  const res = await apiClient.post<DepartmentRead>(ADMIN_BASE, data);
  return res.data;
}

export async function updateDepartment(
  id: string,
  data: DepartmentUpdate,
): Promise<DepartmentRead> {
  const res = await apiClient.put<DepartmentRead>(`${ADMIN_BASE}/${id}`, data);
  return res.data;
}

export async function deleteDepartment(id: string): Promise<void> {
  await apiClient.delete(`${ADMIN_BASE}/${id}`);
}
