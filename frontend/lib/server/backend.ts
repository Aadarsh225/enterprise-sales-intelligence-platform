import { BACKEND_API_URL, BACKEND_TIMEOUT_MS } from "./config";

/**
 * Call the FastAPI backend from the Next.js server.
 *
 * Returns the backend's status and JSON body unchanged. Network failures and
 * timeouts become a 503 so callers never see connection details.
 */
export async function callBackend(
  path: string,
  init: { method?: string; body?: string; token?: string } = {},
): Promise<{ status: number; body: unknown }> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (init.token) headers.Authorization = `Bearer ${init.token}`;

  let response: Response;
  try {
    response = await fetch(`${BACKEND_API_URL}${path}`, {
      method: init.method ?? "GET",
      headers,
      body: init.body,
      cache: "no-store",
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
    });
  } catch {
    return { status: 503, body: { detail: "The NexaSales API is unavailable. Please try again later." } };
  }

  const text = await response.text();
  if (!text) return { status: response.status, body: null };
  try {
    return { status: response.status, body: JSON.parse(text) };
  } catch {
    return { status: response.status, body: { detail: "The NexaSales API returned an unexpected response." } };
  }
}

/** True when a state-changing request comes from this site (CSRF defence in depth). */
export function isSameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (!origin) {
    // Browsers always send Origin on cross-site POST/PUT/DELETE. A missing
    // header means a same-origin navigation or a non-browser client, neither of
    // which can carry this site's SameSite=Strict cookie cross-site.
    return true;
  }
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}
