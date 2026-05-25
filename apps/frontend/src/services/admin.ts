/**
 * API service functions for Admin-only system stats endpoint.
 * SCR-ADM-03: System statistics only.
 *
 * User management (CRUD) is in services/users.ts.
 * All functions require ADMIN role — Bearer token injected automatically.
 */

import { apiClient } from "@/lib/api-client";
import type { DocumentStatus } from "@/types";

const ADMIN_BASE = "/api/v1/admin";

// ── Admin-specific types (SCR-ADM-03) ─────────────────────────────────────────

export interface AdminStats {
  total_documents: number;
  pending_documents: number;
  overdue_documents: number;
  approved_today: number;
  rejected_today: number;
  avg_processing_hours: number;
  documents_by_status: Record<DocumentStatus, number>;
}

// ── Service functions ──────────────────────────────────────────────────────────

export async function fetchAdminStats(): Promise<AdminStats> {
  const res = await apiClient.get<AdminStats>(`${ADMIN_BASE}/stats`);
  return res.data;
}
