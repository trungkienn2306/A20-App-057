// Integration Gateway API service
// Calls /api/v1/integrations/mock/* endpoints

import { apiClient } from "@/lib/api-client";
import type { SISStudentProfile, HRMStaffProfile } from "@/types/integrations";

export async function fetchStudentSIS(studentId: string): Promise<SISStudentProfile> {
  const response = await apiClient.get<SISStudentProfile>(
    `/api/v1/integrations/mock/student-sis/${encodeURIComponent(studentId)}`
  );
  return response.data;
}

export async function fetchStaffHRM(staffId: string): Promise<HRMStaffProfile> {
  const response = await apiClient.get<HRMStaffProfile>(
    `/api/v1/integrations/mock/staff-hrm/${encodeURIComponent(staffId)}`
  );
  return response.data;
}
