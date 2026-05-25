/**
 * API service functions for Document Type endpoints.
 */

import { ApiError, apiClient } from "@/lib/api-client";
import type {
  DocumentTypeRead,
  DocumentTypeCreate,
  DocumentTypeUpdate,
  WorkflowStep,
  FormSchema,
  PaginatedResponse,
} from "@/types";

const ADMIN_BASE = "/api/v1/admin/document-types";
const PUBLIC_BASE = "/api/v1/document-types";

async function fetchDocumentTypeList(baseUrl: string): Promise<DocumentTypeRead[]> {
  try {
    const res = await apiClient.get<PaginatedResponse<DocumentTypeRead>>(baseUrl);
    return res.data.items ?? [];
  } catch (error) {
    if (
      error instanceof ApiError &&
      (error.errorCode === "BACKEND_SERVER_ERROR" || error.statusCode >= 500)
    ) {
      throw new ApiError(
        "API loại hồ sơ đang lỗi phía server. Hãy kiểm tra migration DB và backend logs.",
        "DOCUMENT_TYPES_SERVER_ERROR",
        error.statusCode,
      );
    }
    throw error;
  }
}

export async function fetchAdminDocumentTypes(): Promise<DocumentTypeRead[]> {
  return fetchDocumentTypeList(ADMIN_BASE);
}

export async function fetchDocumentTypes(): Promise<DocumentTypeRead[]> {
  return fetchDocumentTypeList(PUBLIC_BASE);
}

async function fetchDocumentTypeByIdFromBase(
  baseUrl: string,
  id: string,
): Promise<DocumentTypeRead> {
  const res = await apiClient.get<DocumentTypeRead>(`${baseUrl}/${id}`);
  return res.data;
}

export async function fetchAdminDocumentTypeById(
  id: string,
): Promise<DocumentTypeRead> {
  return fetchDocumentTypeByIdFromBase(ADMIN_BASE, id);
}

export async function fetchDocumentTypeById(
  id: string,
): Promise<DocumentTypeRead> {
  return fetchDocumentTypeByIdFromBase(PUBLIC_BASE, id);
}

export async function createDocumentType(
  data: DocumentTypeCreate,
): Promise<DocumentTypeRead> {
  const res = await apiClient.post<DocumentTypeRead>(ADMIN_BASE, data);
  return res.data;
}

export async function updateDocumentType(
  id: string,
  data: DocumentTypeUpdate,
): Promise<DocumentTypeRead> {
  const res = await apiClient.put<DocumentTypeRead>(
    `${ADMIN_BASE}/${id}`,
    data,
  );
  return res.data;
}

/**
 * Soft-delete a document type by marking it inactive.
 * Backend has no DELETE endpoint — uses PUT with is_active: false.
 */
export async function deleteDocumentType(id: string): Promise<DocumentTypeRead> {
  const res = await apiClient.put<DocumentTypeRead>(`${ADMIN_BASE}/${id}`, {
    is_active: false,
  });
  return res.data;
}

export async function updateWorkflow(
  id: string,
  workflowSteps: WorkflowStep[],
): Promise<DocumentTypeRead> {
  function normalizeOnReject(step: WorkflowStep, index: number, totalSteps: number) {
    const raw = step.on_reject;
    const action = raw?.action ?? "TERMINAL_REJECT";
    const reasonRequired = raw?.reason_required ?? true;

    if (action === "ROUTE_TO_STEP") {
      const fallbackStep = index === 0 ? 1 : 0;
      const target =
        typeof raw?.target_step_index === "number" ? raw.target_step_index : fallbackStep;
      const resolvedTarget =
        totalSteps > 1 && target >= 0 && target < totalSteps && target !== index
          ? target
          : fallbackStep;
      return {
        action,
        reason_required: reasonRequired,
        target_step_index: totalSteps > 1 ? resolvedTarget : undefined,
      };
    }

    if (action === "ROUTE_TO_DEPT") {
      return {
        action,
        reason_required: reasonRequired,
        target_dept_id: raw?.target_dept_id,
      };
    }

    return {
      action,
      reason_required: reasonRequired,
    };
  }

  // Backend schema expects step_index/role/auto_approve_if_ai_confident.
  // Keep a compatibility mapper here so UI code can use existing front-end naming.
  const normalizedSteps = workflowSteps.map((step, index, arr) => ({
    step_index:
      typeof (step as unknown as { step_index?: number }).step_index === "number"
        ? (step as unknown as { step_index?: number }).step_index
        : typeof (step as unknown as { step_order?: number }).step_order === "number"
          ? (step as unknown as { step_order?: number }).step_order
          : index,
    dept_id: step.dept_id,
    role:
      (step as { role?: string }).role ??
      (step as { role_required?: string }).role_required ??
      "STAFF",
    action_label: (step as { action_label?: string }).action_label ?? "",
    auto_approve_if_ai_confident:
      (step as { auto_approve_if_ai_confident?: boolean }).auto_approve_if_ai_confident ??
      (step as { ai_auto_route_capable?: boolean }).ai_auto_route_capable ??
      false,
    on_reject: normalizeOnReject(step, index, arr.length),
  }));

  const res = await apiClient.put<DocumentTypeRead>(
    `${ADMIN_BASE}/${id}/workflow`,
    { workflow_steps: normalizedSteps },
  );
  return res.data;
}

export async function deleteSample(id: string): Promise<void> {
  await apiClient.delete(`${ADMIN_BASE}/${id}/sample`);
}

export async function getSamplePresignedUrl(id: string): Promise<string> {
  const res = await apiClient.get<{ url: string }>(`${ADMIN_BASE}/${id}/sample/url`);
  return res.data.url;
}

export async function getPublicSamplePresignedUrl(id: string): Promise<string> {
  const res = await apiClient.get<{ url: string }>(`${PUBLIC_BASE}/${id}/sample/url`);
  return res.data.url;
}

export async function uploadSampleFile(id: string, file: File): Promise<{ doc_type_id: string; s3_key: string; status: string }> {
  const form = new FormData();
  form.append("file", file);
  const res = await apiClient.post(`${ADMIN_BASE}/${id}/sample`, form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data;
}

/**
 * Update the dynamic form schema (form_schema) for a document type.
 * Ground Truth §4: Fields are stored in form_schema.fields (JSON).
 * Uses base PUT /{id} endpoint — backend DocumentTypeUpdate supports form_schema field.
 */
export async function updateFormSchema(
  id: string,
  formSchema: FormSchema,
): Promise<DocumentTypeRead> {
  const res = await apiClient.put<DocumentTypeRead>(
    `${ADMIN_BASE}/${id}`,
    { form_schema: formSchema },
  );
  return res.data;
}
