/**
 * Server-side configuration for reaching the FastAPI backend.
 *
 * NEXT_PUBLIC_API_URL is the backend's public base URL (for example
 * http://127.0.0.1:8000/api/v1). It is not a secret. Browser code never calls
 * it directly: requests go through the Next.js route handlers in app/api.
 */
const DEFAULT_API_URL = "http://127.0.0.1:8000/api/v1";

export const BACKEND_API_URL = (process.env.NEXT_PUBLIC_API_URL || DEFAULT_API_URL).replace(/\/+$/, "");

/** Name of the HttpOnly cookie that carries the backend access token. */
export const SESSION_COOKIE = "nexasales_session";

/** Upper bound for a single backend request. */
export const BACKEND_TIMEOUT_MS = 15_000;
