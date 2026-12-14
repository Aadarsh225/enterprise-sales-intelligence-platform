/**
 * Helpers for the HttpOnly session cookie that holds the backend JWT.
 *
 * The token's signature is NOT verified here: only FastAPI can do that. The
 * expiry is read solely to size the cookie and to skip obviously expired
 * sessions in proxy.ts; every API call is still verified by the backend.
 */

export interface SessionCookieOptions {
  httpOnly: true;
  sameSite: "strict";
  secure: boolean;
  path: "/";
  maxAge: number;
}

/** Seconds since the epoch at which the token expires, or null if unreadable. */
export function tokenExpiry(token: string): number | null {
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  try {
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const payload: unknown = JSON.parse(atob(padded));
    if (typeof payload === "object" && payload !== null && "exp" in payload) {
      const exp = (payload as { exp: unknown }).exp;
      return typeof exp === "number" ? exp : null;
    }
  } catch {
    return null;
  }
  return null;
}

/**
 * True if the token is structurally valid and not yet expired. With
 * `marginSeconds`, it must also stay valid for at least that long.
 */
export function isTokenFresh(token: string | undefined, now = Date.now(), marginSeconds = 0): boolean {
  if (!token) return false;
  const exp = tokenExpiry(token);
  return exp !== null && exp * 1000 > now + marginSeconds * 1000;
}

function isSecure(request: Request): boolean {
  const url = new URL(request.url);
  return url.protocol === "https:" || request.headers.get("x-forwarded-proto") === "https";
}

/** Cookie options: the cookie expires together with the token. */
export function sessionCookieOptions(token: string, request: Request): SessionCookieOptions {
  const exp = tokenExpiry(token);
  const maxAge = exp === null ? 0 : Math.max(0, Math.floor(exp - Date.now() / 1000));
  return { httpOnly: true, sameSite: "strict", secure: isSecure(request), path: "/", maxAge };
}

/** Refresh cookie options: the cookie lasts until the session ends. */
export function refreshCookieOptions(expiresAt: string, request: Request): SessionCookieOptions {
  const end = Date.parse(expiresAt);
  const maxAge = Number.isNaN(end) ? 0 : Math.max(0, Math.floor((end - Date.now()) / 1000));
  return { httpOnly: true, sameSite: "strict", secure: isSecure(request), path: "/", maxAge };
}
