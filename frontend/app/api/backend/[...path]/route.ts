import { type NextRequest, NextResponse } from "next/server";

import { callBackend, isSameOrigin } from "@/lib/server/backend";
import { REFRESH_COOKIE, REFRESH_MARGIN_SECONDS, SESSION_COOKIE } from "@/lib/server/config";
import { clearSession, refreshSession, storeSession, type RefreshedSession } from "@/lib/server/refresh";
import { isTokenFresh } from "@/lib/server/session";

/**
 * Backend-for-frontend gateway: forwards /api/backend/<resource>/... to the
 * FastAPI backend at /api/v1/<resource>/..., adding the bearer token from the
 * HttpOnly session cookie. The browser never sees the token.
 *
 * Only known resources are forwarded, so this route cannot be used to reach
 * arbitrary backend paths. FastAPI still performs all authentication and
 * authorization checks.
 *
 * Sessions are continued here (Day 30): an access token that has expired or
 * is about to is exchanged first using the HttpOnly refresh cookie, and a 401
 * is retried once after a refresh. The refresh token itself is only ever sent
 * to /auth/refresh, never to the resource being called.
 */
const ALLOWED_RESOURCES = new Set(["health", "customers", "products", "categories", "suppliers", "orders", "payments", "inventory", "departments", "employees", "sales-targets", "audit-logs", "imports", "data-quality", "analytics", "insights", "monitoring", "users", "auth"]);
const ALLOWED_AUTH_PATHS = new Set(["me"]);
const SAFE_SEGMENT = /^[A-Za-z0-9_-]+$/;

type Context = { params: Promise<{ path: string[] }> };

async function forward(request: NextRequest, context: Context): Promise<NextResponse> {
  const { path } = await context.params;
  const [resource, ...rest] = path;

  const allowed =
    ALLOWED_RESOURCES.has(resource) &&
    path.every((segment) => SAFE_SEGMENT.test(segment)) &&
    (resource !== "auth" || (rest.length === 1 && ALLOWED_AUTH_PATHS.has(rest[0])));
  if (!allowed) {
    return NextResponse.json({ detail: "Not Found" }, { status: 404 });
  }

  const method = request.method.toUpperCase();
  if (method !== "GET" && !isSameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-site request rejected" }, { status: 403 });
  }

  let token = request.cookies.get(SESSION_COOKIE)?.value;
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
  const body = method === "GET" || method === "DELETE" ? undefined : await request.text();
  const target = `/${path.join("/")}${request.nextUrl.search}`;

  let refreshed: RefreshedSession | null = null;
  if (refreshToken && !isTokenFresh(token, Date.now(), REFRESH_MARGIN_SECONDS)) {
    refreshed = await refreshSession(refreshToken);
    if (refreshed) token = refreshed.accessToken;
  }

  let result = await callBackend(target, { method, body, token });
  if (result.status === 401 && refreshToken && !refreshed) {
    // FastAPI rejects a request before acting on it, so sending it again
    // with a new access token is safe for every method.
    refreshed = await refreshSession(refreshToken);
    if (refreshed) {
      token = refreshed.accessToken;
      result = await callBackend(target, { method, body, token });
    }
  }

  const response =
    result.body === null
      ? new NextResponse(null, { status: result.status })
      : NextResponse.json(result.body, { status: result.status });
  response.headers.set("Cache-Control", "no-store");

  if (result.status === 401 && (token || refreshToken)) {
    // The session can't be continued (expired, revoked or user removed): end it.
    clearSession(response);
  } else if (refreshed) {
    storeSession(response, request, refreshed);
  }
  return response;
}

export const GET = forward;
export const POST = forward;
export const PUT = forward;
export const DELETE = forward;
