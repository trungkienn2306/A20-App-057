/**
 * Axios API client — base instance for all backend calls.
 *
 * Responsibilities:
 * - Injects `X-Request-ID` (correlation id) on every request
 * - Attaches Bearer token from sessionStorage automatically
 * - Parses RFC 7807 error envelopes into a typed ApiError
 * - On 401, clears stored tokens (Dev 1 will hook refresh logic here)
 *
 * Base URL is env-driven — never hardcoded.
 */

import axios, {
  AxiosError,
  AxiosInstance,
  InternalAxiosRequestConfig,
} from "axios";
import type { ApiErrorResponse } from "@/types";
import { getAccessToken, getRefreshToken, setTokens, clearTokens } from "@/lib/auth";

// ── Typed API error ───────────────────────────────────────────────────────────

export class ApiError extends Error {
  public readonly errorCode: string;
  public readonly statusCode: number;
  public readonly timestamp: string;
  public readonly detail?: Array<Record<string, unknown>>;

  /**
   * Accepts either:
   *   - An RFC 7807 envelope object: `new ApiError(envelope)`
   *   - Explicit params:             `new ApiError(message, errorCode, statusCode, timestamp?)`
   *
   * The explicit-params overload keeps tests decoupled from the envelope shape.
   */
  constructor(envelope: ApiErrorResponse);
  constructor(
    message: string,
    errorCode: string,
    statusCode: number,
    timestamp?: string,
  );
  constructor(
    envelopeOrMessage: ApiErrorResponse | string,
    errorCode?: string,
    statusCode?: number,
    timestamp?: string,
  ) {
    if (typeof envelopeOrMessage === "string") {
      super(envelopeOrMessage);
      this.errorCode = errorCode ?? "UNKNOWN_ERROR";
      this.statusCode = statusCode ?? 0;
      this.timestamp = timestamp ?? new Date().toISOString();
      this.detail = undefined;
    } else {
      super(envelopeOrMessage.message);
      this.errorCode = envelopeOrMessage.error_code;
      this.statusCode = envelopeOrMessage.status_code;
      this.timestamp = envelopeOrMessage.timestamp;
      this.detail = envelopeOrMessage.detail;
    }
    this.name = "ApiError";
  }
}

// ── Correlation ID generator ──────────────────────────────────────────────────

function generateCorrelationId(): string {
  // crypto.randomUUID() is available in modern browsers and Node 14.17+
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  // Fallback for older environments
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 9)}`;
}

// ── Factory ───────────────────────────────────────────────────────────────────

function createApiClient(): AxiosInstance {
  const baseURL =
    process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

  const instance = axios.create({
    baseURL,
    timeout: 30_000,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
  });

  // ── Request interceptor ─────────────────────────────────────────────────────
  instance.interceptors.request.use(
    (config: InternalAxiosRequestConfig) => {
      // Inject correlation ID for distributed tracing
      config.headers["X-Request-ID"] = generateCorrelationId();

      // Inject Bearer token if present
      const token = getAccessToken();
      if (token) {
        config.headers["Authorization"] = `Bearer ${token}`;
      }

      return config;
    },
    (error: unknown) => Promise.reject(error),
  );

  // ── Auto-refresh queue ────────────────────────────────────────────────────
  let isRefreshing = false;
  let failedQueue: Array<{
    resolve: (value: unknown) => void;
    reject: (reason?: unknown) => void;
  }> = [];

  function processQueue(error: unknown, token: string | null = null): void {
    failedQueue.forEach(({ resolve, reject }) =>
      error ? reject(error) : resolve(token),
    );
    failedQueue = [];
  }

  // ── Response interceptor ────────────────────────────────────────────────
  instance.interceptors.response.use(
    (response) => response,
    async (error: AxiosError<ApiErrorResponse>) => {
      const original = error.config as InternalAxiosRequestConfig & {
        _retry?: boolean;
      };

      if (error.response) {
        const { status, data } = error.response;

        // 401 — attempt token refresh
        if (status === 401 && !original._retry) {
          const refreshToken = getRefreshToken();
          if (!refreshToken) {
            clearTokens();
            if (typeof window !== "undefined") {
              window.dispatchEvent(new CustomEvent("auth:unauthorized"));
            }
            return Promise.reject(error);
          }

          if (isRefreshing) {
            return new Promise((resolve, reject) => {
              failedQueue.push({ resolve, reject });
            }).then((token) => {
              original.headers["Authorization"] = `Bearer ${token}`;
              return instance(original);
            });
          }

          original._retry = true;
          isRefreshing = true;

          try {
            const { data: refreshData } = await axios.post<{
              access_token: string;
            }>(`${baseURL}/api/v1/auth/refresh`, {
              refresh_token: refreshToken,
            });
            const newToken = refreshData.access_token;
            setTokens(newToken, refreshToken);
            processQueue(null, newToken);
            original.headers["Authorization"] = `Bearer ${newToken}`;
            return instance(original);
          } catch (refreshError) {
            processQueue(refreshError, null);
            clearTokens();
            if (typeof window !== "undefined") {
              window.dispatchEvent(new CustomEvent("auth:unauthorized"));
            }
            return Promise.reject(refreshError);
          } finally {
            isRefreshing = false;
          }
        }

        // Surface RFC 7807 envelope as typed ApiError
        if (data && data.error_code) {
          return Promise.reject(new ApiError(data));
        }

        // Fallback for non-RFC backend errors (e.g. plain 500 text)
        const fallbackMessage =
          status >= 500
            ? "Lỗi máy chủ nội bộ (HTTP 5xx). Vui lòng kiểm tra backend logs."
            : status >= 400
              ? `Yêu cầu không hợp lệ (HTTP ${status}).`
              : `Yêu cầu thất bại (HTTP ${status}).`;
        return Promise.reject(
          new ApiError(
            fallbackMessage,
            status >= 500 ? "BACKEND_SERVER_ERROR" : "HTTP_REQUEST_FAILED",
            status,
          ),
        );
      }

      // Network/CORS/timeout — no response available
      if (error.code === "ERR_NETWORK") {
        return Promise.reject(
          new ApiError(
            "Không kết nối được đến API. Có thể backend chưa chạy hoặc bị CORS/network chặn.",
            "NETWORK_OR_CORS_ERROR",
            0,
          ),
        );
      }
      if (error.code === "ECONNABORTED") {
        return Promise.reject(
          new ApiError(
            "API phản hồi quá chậm (timeout). Vui lòng thử lại.",
            "API_TIMEOUT",
            0,
          ),
        );
      }
      return Promise.reject(
        new ApiError("Lỗi kết nối không xác định.", "UNKNOWN_NETWORK_ERROR", 0),
      );
    },
  );

  return instance;
}

export const apiClient: AxiosInstance = createApiClient();
