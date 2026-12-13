import { api, ApiError, toApiError } from "./client";
import type { UUID } from "./types";

/** The authenticated user as returned by GET /auth/me. */
export interface CurrentUser {
  sub: UUID;
  email: string;
  exp: number;
  first_name: string;
  last_name: string;
  /** Active role names, e.g. "ADMIN". Empty when no role is assigned. */
  roles: string[];
  /** Active permission names granted through those roles, e.g. "order:create". */
  permissions: string[];
}

async function postAuth(path: string, body?: unknown): Promise<void> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Unable to reach the server. Check your connection and try again.");
  }
  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    throw toApiError(response.status, payload);
  }
}

export const authApi = {
  /** Signs in; the access token is stored server-side in an HttpOnly cookie. */
  login: (email: string, password: string) => postAuth("/api/auth/login", { email, password }),
  logout: () => postAuth("/api/auth/logout"),
  /** Creates an account with no role; an administrator assigns one later. */
  register: (account: { first_name: string; last_name: string; email: string; password: string }) =>
    postAuth("/api/auth/register", account),
  me: (signal?: AbortSignal) => api.get<CurrentUser>("/auth/me", signal),
};
