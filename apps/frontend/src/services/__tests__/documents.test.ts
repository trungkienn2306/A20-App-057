import { apiClient } from "@/lib/api-client"
import { describe, it, expect, beforeEach, vi } from "vitest"
import {
  fetchMyDocuments,
  fetchDocumentDetail,
  uploadDocument,
  submitEForm,
} from "../documents"

vi.mock("@/lib/api-client", () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
  },
}))

const mockDocumentList = {
  items: [
    {
      id: 1,
      doc_type_id: 1,
      document_type_name: "Don xin chung nhan",
      status: "PENDING_AI",
      created_at: "2026-04-01T10:00:00Z",
      updated_at: "2026-04-01T10:00:00Z",
      file_name: "don_xin.pdf",
    },
    {
      id: 2,
      doc_type_id: 2,
      document_type_name: "Don xin nghi phep",
      status: "APPROVED_FINAL",
      created_at: "2026-03-28T09:00:00Z",
      updated_at: "2026-03-28T09:00:00Z",
      file_name: "don_nghi_phep.pdf",
    },
  ],
  total: 2,
  page: 1,
  size: 20,
}

const mockDocumentDetail = {
  id: 1,
  doc_type_id: 1,
  document_type_name: "Don xin chung nhan",
  status: "PENDING_AI",
  created_at: "2026-04-01T10:00:00Z",
  updated_at: "2026-04-01T10:00:00Z",
  file_name: "don_xin.pdf",
  file_url: "https://storage.example.com/doc-1.pdf",
  workflow_progress: {
    current_step: 1,
    total_steps: 3,
    current_dept_name: "He thong AI",
  },
  ai_analysis: null,
  routing_history: [
    {
      dept_name: "He thong AI",
      action: "Tiep nhan ho so",
      timestamp: "2026-04-01T10:01:00Z",
    },
  ],
}

describe("documents service", () => {
  const apiGetMock = apiClient.get as unknown as { mockResolvedValue: (value: unknown) => void; mock: { calls: unknown[][] } }
  const apiPostMock = apiClient.post as unknown as { mockResolvedValue: (value: unknown) => void; mock: { calls: unknown[][] } }

  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe("fetchMyDocuments", () => {
    it("calls GET /api/v1/documents/my and returns data", async () => {
      apiGetMock.mockResolvedValue({ data: mockDocumentList })

      const result = await fetchMyDocuments()

      expect(apiClient.get).toHaveBeenCalledWith("/api/v1/documents/my", {
        params: { page: 1, size: 20 },
      })
      expect(result).toEqual(mockDocumentList)
    })

    it("accepts optional page and size params", async () => {
      apiGetMock.mockResolvedValue({ data: mockDocumentList })

      await fetchMyDocuments({ page: 2, size: 10 })

      expect(apiClient.get).toHaveBeenCalledWith("/api/v1/documents/my", {
        params: { page: 2, size: 10 },
      })
    })
  })

  describe("fetchDocumentDetail", () => {
    it("calls GET /api/v1/documents/:id and returns detail", async () => {
      apiGetMock.mockResolvedValue({ data: mockDocumentDetail })

      const result = await fetchDocumentDetail("1")

      expect(apiClient.get).toHaveBeenCalledWith("/api/v1/documents/1")
      expect(result).toEqual(mockDocumentDetail)
      expect(result.workflow_progress.current_dept_name).toBe("He thong AI")
      expect(result.routing_history).toHaveLength(1)
    })
  })

  describe("uploadDocument", () => {
    it("calls POST /api/v1/documents/upload with FormData", async () => {
      const mockResponse = {
        data: {
          document_id: "33333333-3333-3333-3333-333333333333",
          status: "PENDING_AI",
          file_url: "http://example.com/doc.pdf",
          message: "ok",
        },
      }
      apiPostMock.mockResolvedValue(mockResponse)

      const file = new File(["content"], "test.pdf", { type: "application/pdf" })
      const result = await uploadDocument({
        file,
        doc_type_id: "11111111-1111-1111-1111-111111111111",
      })

      expect(apiClient.post).toHaveBeenCalledWith(
        "/api/v1/documents/upload",
        expect.any(FormData),
        { headers: { "Content-Type": "multipart/form-data" } },
      )
      expect(result.document_id).toBe("33333333-3333-3333-3333-333333333333")
    })

    it("includes optional form_data in request as JSON string", async () => {
      apiPostMock.mockResolvedValue({
        data: {
          document_id: "33333333-3333-3333-3333-333333333333",
          status: "PENDING_AI",
          file_url: "http://example.com/doc.pdf",
          message: "ok",
        },
      })

      const file = new File(["content"], "form.pdf", { type: "application/pdf" })
      await uploadDocument({
        file,
        doc_type_id: "22222222-2222-2222-2222-222222222222",
        form_data: { full_name: "Nguyen Van A", student_id: "SV001" },
      })

      const formDataArg = apiPostMock.mock.calls[0][1] as FormData
      expect(formDataArg.get("file")).toBeTruthy()
      expect(formDataArg.get("doc_type_id")).toBe("22222222-2222-2222-2222-222222222222")
      expect(formDataArg.get("form_data")).toBe(
        JSON.stringify({ full_name: "Nguyen Van A", student_id: "SV001" }),
      )
    })
  })

  describe("submitEForm", () => {
    it("sends multipart payload and maps FILE_UPLOAD to file__<field_id>", async () => {
      apiPostMock.mockResolvedValue({
        data: {
          document_id: "44444444-4444-4444-4444-444444444444",
          status: "ROUTED_STEP_0",
        },
      })

      const file = new File(["binary"], "letter.pdf", { type: "application/pdf" })
      await submitEForm({
        doc_type_id: "11111111-1111-1111-1111-111111111111",
        values: {
          full_name: "Nguyen Van A",
          student_letter: file,
        },
        fields: [
          { id: "full_name", type: "SHORT_TEXT", label: "Full Name", required: true },
          { id: "student_letter", type: "FILE_UPLOAD", label: "Letter", required: true },
        ],
      })

      expect(apiClient.post).toHaveBeenCalledWith(
        "/api/v1/documents/e-form",
        expect.any(FormData),
        { headers: { "Content-Type": "multipart/form-data" } },
      )

      const formDataArg = apiPostMock.mock.calls[0][1] as FormData
      expect(formDataArg.get("doc_type_id")).toBe("11111111-1111-1111-1111-111111111111")
      expect(formDataArg.get("form_data")).toBe(
        JSON.stringify({ full_name: "Nguyen Van A" }),
      )
      expect(formDataArg.get("file__student_letter")).toBe(file)
    })

    it("auto-detects File values even when fields are not passed", async () => {
      apiPostMock.mockResolvedValue({
        data: {
          document_id: "55555555-5555-5555-5555-555555555555",
          status: "ROUTED_STEP_0",
        },
      })

      const file = new File(["binary"], "absence.pdf", { type: "application/pdf" })
      await submitEForm({
        doc_type_id: "22222222-2222-2222-2222-222222222222",
        values: {
          proof_of_absence: file,
          reason: "Medical leave",
        },
      })

      const formDataArg = apiPostMock.mock.calls[0][1] as FormData
      expect(formDataArg.get("form_data")).toBe(
        JSON.stringify({ reason: "Medical leave" }),
      )
      expect(formDataArg.get("file__proof_of_absence")).toBe(file)
    })

    it("appends all files when FILE_UPLOAD allow_multiple is enabled", async () => {
      apiPostMock.mockResolvedValue({
        data: {
          document_id: "66666666-6666-6666-6666-666666666666",
          status: "ROUTED_STEP_0",
        },
      })

      const fileOne = new File(["binary-1"], "proof-1.pdf", { type: "application/pdf" })
      const fileTwo = new File(["binary-2"], "proof-2.pdf", { type: "application/pdf" })
      const files = {
        0: fileOne,
        1: fileTwo,
        length: 2,
        item: (index: number) => (index === 0 ? fileOne : index === 1 ? fileTwo : null),
      } as unknown as FileList

      await submitEForm({
        doc_type_id: "77777777-7777-7777-7777-777777777777",
        values: {
          attachments: files,
        },
        fields: [
          {
            id: "attachments",
            type: "FILE_UPLOAD",
            label: "Attachments",
            required: true,
            allow_multiple: true,
          },
        ],
      })

      const formDataArg = apiPostMock.mock.calls[0][1] as FormData
      const uploadedFiles = formDataArg.getAll("file__attachments")
      expect(uploadedFiles).toHaveLength(2)
      expect(uploadedFiles[0]).toBe(fileOne)
      expect(uploadedFiles[1]).toBe(fileTwo)
    })
  })
})
