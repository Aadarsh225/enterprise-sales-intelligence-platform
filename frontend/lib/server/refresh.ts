import type { NextResponse } from "next/server";

import { callBackend } from "./backend";
import { REFRESH_COOKIE, SESSION_COOKIE } from "./config";
import { refreshCookieOptions, sessionCookieOptions } from "./session";

/** New credentials from FastAPI's POST /auth/refresh. */
export interface RefreshedSession {
  accessToken: string;
  /** Null when a parallel request already rotated the token: keep the cookie it set. */
  refreshToken: string | null;
  refreshExpiresAt: string;
}

function isRefreshBody(body: unknown): body is {
  data: { access_token: string; refresh_token: string | null; refresh_expires_at: string };
} {
  if (typeof body !== "object" || body === null || !("data" in body)) return false;
  const data = (body as { data: unknown }).data;
  if (typeof data !== "object" || data === null) return false;
  const d = data as Record<string, unknown>;
  return (
    typeof d.access_token === "string" &&
    (typeof d.refresh_token === "string" || d.refresh_token === null) &&
    typeof d.refresh_expires_at === "string"
  );
}

/**
 * Exchange the refresh token for new credentials. Returns null when the
 * session cannot be continued (expired, revoked, inactive account or the API
 * is unreachable); the caller then signs the user out.
 */
export async function refreshSession(refreshToken: string | undefined): Promise<RefreshedSession | null> {
  if (!refreshToken) return null;
  const result = await callBackend("/auth/refresh", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (result.status !== 200 || !isRefreshBody(result.body)) return null;
  const { access_token, refresh_token, refresh_expires_at } = result.body.data;
  return { accessToken: access_token, refreshToken: refresh_token, refreshExpiresAt: refresh_expires_at };
}

/** Store new credentials in the HttpOnly cookies. */
export function storeSession(
  response: NextResponse,
  request: Request,
  session: { accessToken: string; refreshToken: string | null; refreshExpiresAt: string },
): void {
  response.cookies.set(SESSION_COOKIE, session.accessToken, sessionCookieOptions(session.accessToken, request));
  if (session.refreshToken) {
    response.cookies.set(REFRESH_COOKIE, session.refreshToken, refreshCookieOptions(session.refreshExpiresAt, request));
  }
}

/** Remove both session cookies. */
export function clearSession(response: NextResponse): void {
  response.cookies.delete(SESSION_COOKIE);
  response.cookies.delete(REFRESH_COOKIE);
}
