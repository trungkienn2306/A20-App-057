import { apiClient } from "@/lib/api-client"
import type {
  GroupedDocumentList,
  DocumentDetail as StaffDocumentDetail,
  ClaimResponse,
  WorkflowActionRequest,
  ApprovalHistoryEntry,
  PaginatedResponse,
  FormField,
} from "@/types"

type RoutedStepStatus = `ROUTED_STEP_${number}`

export type DocumentStatus =
  | "SUBMITTED"
  | "PENDING_AI"
  | "PENDING_REVIEW_MANUAL"
  | "PROCESSING"
  | "APPROVED_FINAL"
  | "REJECTED"
  | "NEEDS_UPDATE"
  | RoutedStepStatus

export interface DocumentListItem {
  id: string
  doc_type_id: string | null
  document_type_name: string
  status: DocumentStatus
  current_dept_name?: string | null
  created_at: string
  updated_at: string
  file_name: string
}

export interface WorkflowProgress {
  current_step: number
  total_steps: number
  current_dept_name: string
}

export interface AIAnalysis {
  confidence: number | null
  extracted_data: Record<string, unknown> | null
}

export interface RoutingHistoryItem {
  dept_name: string
  action: string
  timestamp: string
  created_at?: string
  actor_name?: string
  comment?: string | null
}

export interface DocumentDetail extends DocumentListItem {
  file_url: string | null
  form_data: Record<string, unknown> | null
  form_schema: { fields: Array<{ id: string; label: string; type: string }> } | null
  workflow_progress: WorkflowProgress
  ai_analysis: AIAnalysis | null
  routing_history: RoutingHistoryItem[]
}

export interface DocumentListResponse {
  items: DocumentListItem[]
  total: number
  page: number
  size: number
}

export interface UploadDocumentParams {
  file: File
  doc_type_id: string
  form_data?: Record<string, unknown>
}

export interface UploadDocumentResponse {
  document_id: string
  status: DocumentStatus
  file_url: string
  message: string
}

export async function fetchMyDocuments(
  params: { page?: number; size?: number } = {},
): Promise<DocumentListResponse> {
  const { page = 1, size = 20 } = params
  const { data } = await apiClient.get<DocumentListResponse>("/api/v1/documents/my", {
    params: { page, size },
  })
  return data
}

export async function fetchDocumentDetail(id: string): Promise<DocumentDetail> {
  const { data } = await apiClient.get<
    DocumentDetail & {
      doc_type_name?: string
      file_name?: string
    }
  >(`/api/v1/documents/${id}`)

  return {
    ...data,
    document_type_name: data.document_type_name || data.doc_type_name || "",
    file_name: data.file_name || "",
  }
}

export async function uploadDocument(
  params: UploadDocumentParams,
): Promise<UploadDocumentResponse> {
  const formData = new FormData()
  formData.append("file", params.file)
  formData.append("doc_type_id", String(params.doc_type_id))
  if (params.form_data) {
    formData.append("form_data", JSON.stringify(params.form_data))
  }
  const { data } = await apiClient.post<UploadDocumentResponse>(
    "/api/v1/documents/upload",
    formData,
    { headers: { "Content-Type": "multipart/form-data" } },
  )
  return data
}

// ── Staff / Approver service functions (Dev 2 — SCR-STF-01, SCR-STF-02, SCR-STF-03) ──

/**
 * Fetch documents grouped by doc_type for the staff swimlane dashboard.
 * GET /api/v1/documents/grouped
 */
export async function fetchDocumentsGrouped(): Promise<GroupedDocumentList[]> {
  const { data } = await apiClient.get<GroupedDocumentList[]>(
    "/api/v1/documents/grouped",
  )
  return data
}

/**
 * Fetch a single document with full detail for the review split-screen.
 * GET /api/v1/documents/:id
 */
export async function fetchDocumentById(id: string): Promise<StaffDocumentDetail> {
  const { data } = await apiClient.get<StaffDocumentDetail>(
    `/api/v1/documents/${id}`,
  )
  return data
}

/**
 * Claim a document for review (pessimistic lock).
 * POST /api/v1/documents/:id/claim
 */
export async function claimDocument(id: string): Promise<ClaimResponse> {
  const { data } = await apiClient.post<ClaimResponse>(
    `/api/v1/documents/${id}/claim`,
  )
  return data
}

/**
 * Release claim on a document.
 * DELETE /api/v1/documents/:id/claim
 */
export async function unclaimDocument(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/documents/${id}/claim`)
}

/**
 * Submit a workflow action (APPROVED, REJECTED, REQUEST_REVISION, TRANSFERRED).
 * POST /api/v1/documents/:id/workflow-action
 */
export async function submitWorkflowAction(
  id: string,
  payload: WorkflowActionRequest,
): Promise<StaffDocumentDetail> {
  const { data } = await apiClient.post<StaffDocumentDetail>(
    `/api/v1/documents/${id}/workflow-action`,
    payload,
  )
  return data
}

/**
 * Fetch review history for the current staff user.
 * GET /api/v1/documents/review-history
 */
export async function fetchReviewHistory(): Promise<PaginatedResponse<ApprovalHistoryEntry>> {
  const { data } = await apiClient.get<PaginatedResponse<ApprovalHistoryEntry>>(
    "/api/v1/documents/review-history",
  )
  return data
}

// ── Student E-Form submission (Dev 2 — SCR-STU-04) ────────────────────────────

export interface EFormSubmitRequest {
  doc_type_id: string
  values: Record<string, unknown>
  fields?: FormField[]
}

export interface EFormSubmitResponse {
  document_id: string
  status: string
}

function isFileValue(value: unknown): value is File {
  return typeof File !== "undefined" && value instanceof File
}

function isFileListValue(value: unknown): value is FileList {
  if (typeof FileList !== "undefined" && value instanceof FileList) {
    return true
  }
  if (!value || typeof value !== "object") {
    return false
  }
  const candidate = value as { length?: unknown; item?: (index: number) => unknown }
  if (typeof candidate.length !== "number" || typeof candidate.item !== "function") {
    return false
  }
  const first = candidate.length > 0 ? candidate.item(0) : null
  return first == null || isFileValue(first)
}

export function splitEFormValues(
  values: Record<string, unknown>,
  fields: FormField[] = [],
): {
  jsonPayload: Record<string, unknown>
  fileEntries: Array<{ fieldId: string; file: File }>
} {
  const fieldById = new Map(fields.map((field) => [field.id, field]))
  const jsonPayload: Record<string, unknown> = {}
  const fileEntries: Array<{ fieldId: string; file: File }> = []

  for (const [fieldId, value] of Object.entries(values)) {
    const field = fieldById.get(fieldId)
    const fieldType = field?.type
    const isFileLike = isFileValue(value) || isFileListValue(value)
    if (fieldType === "FILE_UPLOAD" || isFileLike) {
      if (isFileValue(value)) {
        fileEntries.push({ fieldId, file: value })
        continue
      }
      if (isFileListValue(value) && value.length > 0) {
        const selectedFiles = field?.allow_multiple ? Array.from(value) : [value[0]]
        for (const file of selectedFiles) {
          fileEntries.push({ fieldId, file })
        }
        continue
      }
      continue
    }

    if (value !== undefined) {
      jsonPayload[fieldId] = value
    }
  }

  return { jsonPayload, fileEntries }
}

export function buildEFormMultipartPayload(
  payload: EFormSubmitRequest,
): FormData {
  const formData = new FormData()
  const { jsonPayload, fileEntries } = splitEFormValues(payload.values, payload.fields)

  formData.append("doc_type_id", String(payload.doc_type_id))
  formData.append("form_data", JSON.stringify(jsonPayload))
  for (const { fieldId, file } of fileEntries) {
    formData.append(`file__${fieldId}`, file)
  }

  return formData
}

/**
 * Submit a dynamically-rendered e-form.
 * POST /api/v1/documents/e-form
 * Always sends multipart/form-data to support FILE_UPLOAD fields.
 */
export async function submitEForm(payload: EFormSubmitRequest): Promise<EFormSubmitResponse> {
  const multipartPayload = buildEFormMultipartPayload(payload)
  const { data } = await apiClient.post<EFormSubmitResponse>(
    "/api/v1/documents/e-form",
    multipartPayload,
    { headers: { "Content-Type": "multipart/form-data" } },
  )
  return data
}
