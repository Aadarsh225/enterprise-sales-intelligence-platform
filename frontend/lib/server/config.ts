/**
 * Server-side configuration for reaching the FastAPI backend.
 *
 * BACKEND_API_URL (server-only, read when the server starts) or
 * NEXT_PUBLIC_API_URL (fixed into the build) is the backend's base URL, for
 * example http://127.0.0.1:8000/api/v1. Neither is a secret. BACKEND_API_URL
 * wins, so one built image (Docker, Azure) can point at any backend. Browser
 * code never calls the backend directly: requests go through the Next.js
 * route handlers in app/api.
 */
const DEFAULT_API_URL = "http://127.0.0.1:8000/api/v1";

export const BACKEND_API_URL = (process.env.BACKEND_API_URL || process.env.NEXT_PUBLIC_API_URL || DEFAULT_API_URL).replace(/\/+$/, "");

/** Name of the HttpOnly cookie that carries the backend access token. */
export const SESSION_COOKIE = "nexasales_session";

/**
 * Name of the HttpOnly cookie that carries the refresh token (Day 30). It is
 * only ever sent to FastAPI's /auth/refresh and /auth/logout, never with
 * other API calls.
 */
export const REFRESH_COOKIE = "nexasales_refresh";

/** Refresh the access token when it has less than this many seconds left. */
export const REFRESH_MARGIN_SECONDS = 60;

/** Upper bound for a single backend request. */
export const BACKEND_TIMEOUT_MS = 15_000;
