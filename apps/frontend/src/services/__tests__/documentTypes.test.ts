import { apiClient } from "@/lib/api-client"
import { beforeEach, describe, expect, it, vi } from "vitest"
import {
  fetchAdminDocumentTypeById,
  fetchAdminDocumentTypes,
  fetchDocumentTypeById,
  fetchDocumentTypes,
} from "../documentTypes"

vi.mock("@/lib/api-client", () => ({
  apiClient: {
    get: vi.fn(),
  },
  ApiError: class ApiError extends Error {
    errorCode: string
    statusCode: number

    constructor(message: string, errorCode: string, statusCode: number) {
      super(message)
      this.errorCode = errorCode
      this.statusCode = statusCode
    }
  },
}))

const mockDocumentTypesResponse = {
  items: [
    {
      id: "11111111-1111-1111-1111-111111111111",
      name: "Draft Doc Type",
      sla_hours: 24,
      workflow_steps: [],
      is_active: true,
      allow_scan: true,
      allow_eform: true,
    },
  ],
  total: 1,
  page: 1,
  size: 20,
}

describe("documentTypes service", () => {
  const apiGetMock = apiClient.get as unknown as {
    mockResolvedValue: (value: unknown) => void
  }

  beforeEach(() => {
    vi.clearAllMocks()
  })

  it("fetches admin document types from admin endpoint", async () => {
    apiGetMock.mockResolvedValue({ data: mockDocumentTypesResponse })

    const result = await fetchAdminDocumentTypes()

    expect(apiClient.get).toHaveBeenCalledWith("/api/v1/admin/document-types")
    expect(result).toEqual(mockDocumentTypesResponse.items)
  })

  it("fetches student document types from public endpoint", async () => {
    apiGetMock.mockResolvedValue({ data: mockDocumentTypesResponse })

    const result = await fetchDocumentTypes()

    expect(apiClient.get).toHaveBeenCalledWith("/api/v1/document-types")
    expect(result).toEqual(mockDocumentTypesResponse.items)
  })

  it("fetches admin document type detail from admin endpoint", async () => {
    apiGetMock.mockResolvedValue({ data: mockDocumentTypesResponse.items[0] })

    const result = await fetchAdminDocumentTypeById("11111111-1111-1111-1111-111111111111")

    expect(apiClient.get).toHaveBeenCalledWith(
      "/api/v1/admin/document-types/11111111-1111-1111-1111-111111111111",
    )
    expect(result).toEqual(mockDocumentTypesResponse.items[0])
  })

  it("fetches student document type detail from public endpoint", async () => {
    apiGetMock.mockResolvedValue({ data: mockDocumentTypesResponse.items[0] })

    const result = await fetchDocumentTypeById("11111111-1111-1111-1111-111111111111")

    expect(apiClient.get).toHaveBeenCalledWith(
      "/api/v1/document-types/11111111-1111-1111-1111-111111111111",
    )
    expect(result).toEqual(mockDocumentTypesResponse.items[0])
  })
})
