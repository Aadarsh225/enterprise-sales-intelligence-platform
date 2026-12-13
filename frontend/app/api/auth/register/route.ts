import { NextResponse } from "next/server";

import { callBackend, isSameOrigin } from "@/lib/server/backend";

const FIELDS = ["first_name", "last_name", "email", "password"] as const;

/**
 * Create an account through FastAPI's public POST /auth/register.
 *
 * The new account has no role, so it can sign in but see no data until an
 * administrator assigns one (python -m app.cli assign-role). No session is
 * started here: the user signs in afterwards like anyone else.
 */
export async function POST(request: Request): Promise<NextResponse> {
  const headers = { "Cache-Control": "no-store" };
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-site request rejected" }, { status: 403, headers });
  }

  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid request body" }, { status: 400, headers });
  }
  const values = (payload ?? {}) as Record<string, unknown>;
  if (!FIELDS.every((field) => typeof values[field] === "string")) {
    return NextResponse.json({ detail: "First name, last name, email and password are required" }, { status: 422, headers });
  }

  // Forward only the known fields, so nothing else can reach the backend.
  const body = Object.fromEntries(FIELDS.map((field) => [field, values[field]]));
  const result = await callBackend("/auth/register", { method: "POST", body: JSON.stringify(body) });

  if (result.status !== 201) {
    return NextResponse.json(result.body ?? { detail: "Registration failed" }, { status: result.status, headers });
  }
  return NextResponse.json({ success: true, message: "Account created" }, { status: 201, headers });
}
