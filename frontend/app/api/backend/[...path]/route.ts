import { type NextRequest, NextResponse } from "next/server";

import { callBackend, isSameOrigin } from "@/lib/server/backend";
import { SESSION_COOKIE } from "@/lib/server/config";

/**
 * Backend-for-frontend gateway: forwards /api/backend/<resource>/... to the
 * FastAPI backend at /api/v1/<resource>/..., adding the bearer token from the
 * HttpOnly session cookie. The browser never sees the token.
 *
 * Only known resources are forwarded, so this route cannot be used to reach
 * arbitrary backend paths. FastAPI still performs all authentication and
 * authorization checks.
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

  const token = request.cookies.get(SESSION_COOKIE)?.value;
  const body = method === "GET" || method === "DELETE" ? undefined : await request.text();
  const result = await callBackend(`/${path.join("/")}${request.nextUrl.search}`, { method, body, token });

  const response =
    result.body === null
      ? new NextResponse(null, { status: result.status })
      : NextResponse.json(result.body, { status: result.status });
  response.headers.set("Cache-Control", "no-store");

  // The backend rejected the token (expired, invalid or user removed): end the session.
  if (result.status === 401 && token) {
    response.cookies.delete(SESSION_COOKIE);
  }
  return response;
}

export const GET = forward;
export const POST = forward;
export const PUT = forward;
export const DELETE = forward;
