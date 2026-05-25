// Integration Gateway types — mirrors backend schemas/integrations.py

export interface SISStudentProfile {
  student_id: string;
  full_name: string;
  email: string;
  faculty: string;
  major: string;
  intake_year: number;
  gpa: number;
  tuition_debt: number; // VND; 0 = no debt
  attendance_violation: boolean;
  academic_warning: boolean;
  enrollment_status: "ACTIVE" | "SUSPENDED" | "GRADUATED" | "DEFERRED";
  phone: string;
  // Observability
  source: "mock" | "real";
  cached: boolean;
}

export interface HRMStaffProfile {
  staff_id: string;
  full_name: string;
  email: string;
  department: string;
  position: string;
  leave_days_remaining: number;
  on_leave_today: boolean;
  source: "mock" | "real";
  cached: boolean;
}
