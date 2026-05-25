import { apiClient } from "@/lib/api-client";
import {
  setTokens,
  setUserContext,
  getAccessToken,
  clearTokens,
} from "@/lib/auth";
import type { UserContext } from "@/types";

export interface LoginRequest {
  email: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user?: UserContext;
}

function parseUserFromAccessToken(token: string): UserContext | null {
  try {
    const [, payloadPart] = token.split(".");
    if (!payloadPart) return null;
    const base64 = payloadPart.replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const json = JSON.parse(atob(padded)) as Record<string, unknown>;

    const id = typeof json.id === "string" ? json.id : null;
    const role = typeof json.role === "string" ? json.role : null;
    if (!id || !role) return null;

    return {
      id,
      email: typeof json.email === "string" ? json.email : "",
      role: role as UserContext["role"],
      dept_id: typeof json.dept_id === "string" ? json.dept_id : null,
    };
  } catch {
    return null;
  }
}

export async function login(credentials: LoginRequest): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>(
    "/api/v1/auth/login",
    credentials,
  );
  setTokens(data.access_token, data.refresh_token);
  const userFromResponse = data.user;
  if (userFromResponse) {
    setUserContext(userFromResponse);
  } else {
    const userFromToken = parseUserFromAccessToken(data.access_token);
    if (userFromToken) {
      setUserContext({
        ...userFromToken,
        email: credentials.email,
      });
    }
  }
  return data;
}

export function logout(): void {
  clearTokens();
}

export function isAuthenticated(): boolean {
  return getAccessToken() !== null;
}
