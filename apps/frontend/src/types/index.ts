/**
 * Shared TypeScript types — mirrors backend Pydantic schemas.
 * Dev 2 owns: Department, DocumentType, Document (staff view), Approval.
 * Dev 1 owns: User, StudentProfile — referenced here by ID only.
 *
 * Keep in sync with: apps/backend/app/schemas/
 */

// ── Primitives ────────────────────────────────────────────────────────────────

export type UUID = string;
export type ISODateString = string;

// ── Enums (mirror backend enums.py) ──────────────────────────────────────────

export type DepartmentType = "OFFICE" | "FACULTY";

export type DocumentStatus =
  | "SUBMITTED"
  | "PENDING_AI"
  | "ROUTED_STEP_0"
  | "ROUTED_STEP_1"
  | "ROUTED_STEP_2"
  | "ROUTED_STEP_3"
  | "ROUTED_STEP_4"
  | "ROUTED_STEP_5"
  | "ROUTED_STEP_6"
  | "ROUTED_STEP_7"
  | "ROUTED_STEP_8"
  | "ROUTED_STEP_9"
  | "PROCESSING"
  | "NEEDS_UPDATE"
  | "REJECTED"
  | "APPROVED_FINAL"
  | "INVALID_IMAGE_REJECTED"
  | "PENDING_REVIEW_MANUAL";

export type ApprovalAction =
  | "VERIFIED"
  | "REJECTED"
  | "APPROVED"
  | "REQUEST_REVISION"
  | "TRANSFERRED";

export type UserRole = "STUDENT" | "STAFF" | "APPROVER" | "ADMIN";

// ── Auth / User context (shared with Dev 1) ───────────────────────────────────

export interface UserContext {
  id: UUID;
  role: UserRole;
  dept_id: UUID | null;
  email: string;
  full_name?: string; // Optional — set by auth flow (Dev1). Falls back to email for display.
}

export interface AuthTokens {
  access_token: string;
  token_type: "bearer";
  expires_in: number; // seconds
}

// ── Department (SCR-ADM-01) ───────────────────────────────────────────────────

export interface DepartmentRead {
  id: UUID;
  name: string;
  code: string;
  type: DepartmentType;
  created_at: ISODateString;
}

export interface DepartmentCreate {
  name: string;
  code: string;
  type: DepartmentType;
}

export type DepartmentUpdate = Partial<DepartmentCreate>;

// ── Document Type / Workflow (SCR-ADM-02, SCR-ADM-03) ────────────────────────

// ── on_reject routing config (per workflow step) ─────────────────────────────

export type OnRejectAction =
  | "TERMINAL_REJECT"    // Document bị hủy vĩnh viễn
  | "RETURN_TO_STUDENT"  // Trả về sinh viên để bổ sung (NEEDS_UPDATE)
  | "ROUTE_TO_STEP"      // Quay về bước chỉ định
  | "ROUTE_TO_DEPT";     // Chuyển sang phòng ban khác

export interface OnRejectConfig {
  action: OnRejectAction;
  reason_required: boolean;       // true → comment bắt buộc
  target_step_index?: number;     // dùng khi action = ROUTE_TO_STEP
  target_dept_id?: UUID;          // dùng khi action = ROUTE_TO_DEPT
}

export interface WorkflowStep {
  step_index: number;
  dept_id: UUID;
  dept_name?: string;
  role: string;                            // "STAFF" | "APPROVER"
  action_label?: string;
  auto_approve_if_ai_confident?: boolean;
  on_reject?: OnRejectConfig;
}

// ── Dynamic Form Schema (SCR-ADM-02 Form Builder) ────────────────────────────

export type FormFieldType =
  | "SHORT_TEXT"    // Single-line text input
  | "PARAGRAPH"     // Multi-line textarea
  | "NUMBER"        // Numeric input
  | "DATE"          // Date picker
  | "EMAIL"         // Email input
  | "SINGLE_CHOICE" // Radio buttons
  | "MULTI_CHOICE"  // Checkboxes
  | "DROPDOWN"      // Select dropdown
  | "SCALE"         // Range slider (1–10)
  | "FILE_UPLOAD";  // File input

export interface FormField {
  id: string;                    // unique key, used as form field name
  type: FormFieldType;
  label: string;
  required: boolean;
  placeholder?: string;
  options?: string[];            // for SINGLE_CHOICE, MULTI_CHOICE, DROPDOWN
  max_length?: number;           // for SHORT_TEXT, PARAGRAPH
  min?: number;                  // for SCALE, NUMBER
  max?: number;                  // for SCALE, NUMBER
  accept?: string;               // for FILE_UPLOAD (e.g. ".pdf,.jpg")
  allow_multiple?: boolean;      // for FILE_UPLOAD
}

export interface FormSchema {
  fields: FormField[];
}

export interface DocumentTypeRead {
  id: UUID;
  name: string;
  sla_hours: number;
  workflow_steps: WorkflowStep[];
  required_fields: Record<string, unknown> | null;
  form_schema?: FormSchema | null;
  sample_markdown?: string | null;
  sample_markdown_url?: string | null;
  sample_status?: "NONE" | "PROCESSING" | "READY" | "FAILED" | null;
}

export interface DocumentTypeCreate {
  name: string;
  sla_hours: number;
  workflow_steps: WorkflowStep[];
  required_fields?: Record<string, unknown>;
  form_schema?: FormSchema;
}

export type DocumentTypeUpdate = Partial<DocumentTypeCreate>;

// ── Document list / detail (SCR-STF-01, SCR-STF-02) ─────────────────────────

export interface LockedByInfo {
  id: UUID;
  display_name: string;
}

export interface DocumentListItem {
  id: UUID;
  doc_type_id: UUID;
  doc_type_name: string;
  status: DocumentStatus;
  current_step_index: number;
  sla_deadline: ISODateString;
  is_overdue: boolean;
  is_near_deadline: boolean; // true if < 4 hours remaining
  locked_by: LockedByInfo | null;
  ai_confidence: number | null;
  created_at: ISODateString;
}

export interface GroupedDocumentList {
  doc_type_id: UUID;
  doc_type_name: string;
  documents: DocumentListItem[];
  total: number;
}

export interface ApprovalHistoryEntry {
  id: UUID;
  actor_id: UUID;
  actor_name: string;
  action: ApprovalAction;
  comment: string | null;
  created_at: ISODateString;
}

export interface DocumentDetail extends DocumentListItem {
  student_id: UUID;
  file_url: string | null;
  ocr_raw_text: string | null;
  form_data: Record<string, unknown> | null;
  form_schema: { fields: FormField[] } | null;
  extracted_data: Record<string, unknown> | null;
  external_context: Record<string, unknown> | null;
  workflow_progress: WorkflowStep[];
  routing_history: ApprovalHistoryEntry[];
  current_dept_id: UUID | null;
}

// ── Claim / Unclaim (pessimistic lock) ───────────────────────────────────────

export interface ClaimResponse {
  id: UUID;
  status: DocumentStatus;
  locked_by_id: UUID;
  locked_at: ISODateString;
  message: string;
}

// ── Workflow action (FSM) ─────────────────────────────────────────────────────

export interface WorkflowActionRequest {
  action: ApprovalAction;
  comment?: string;
}

// ── Paginated response envelope ───────────────────────────────────────────────

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

// ── Error envelope (RFC 7807) ─────────────────────────────────────────────────

export interface ApiErrorResponse {
  error_code: string;
  message: string;
  status_code: number;
  timestamp: ISODateString;
  detail?: Array<Record<string, unknown>>;
}

// ── API query params ──────────────────────────────────────────────────────────

export interface DocumentListParams {
  page?: number;
  size?: number;
  status?: DocumentStatus;
  dept_id?: UUID;
}

export interface DepartmentListParams {
  type?: DepartmentType;
}

// ─── DEV1-MERGE ──────────────────────────────────────────────────────────────
// Developer 1 owns: UserLoginRequest, AuthResponse, StudentProfileRead
// Placeholders (do not implement — Dev1 will fill these):
// export interface UserLoginRequest { email: string; password: string }
// export interface AuthResponse { access_token: string; token_type: "bearer"; expires_in: number }
// export interface StudentProfileRead { id: UUID; student_code: string; full_name: string; dept_id: UUID; email: string }
// ─────────────────────────────────────────────────────────────────────────────
