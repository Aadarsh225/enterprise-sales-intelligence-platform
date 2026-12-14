import { NextResponse } from "next/server";

import { callBackend, isSameOrigin } from "@/lib/server/backend";
import { storeSession } from "@/lib/server/refresh";

interface LoginSuccess {
  data: {
    access_token: string;
    token_type: string;
    user: unknown;
    refresh_token?: string;
    refresh_expires_at?: string;
  };
}

function isLoginSuccess(body: unknown): body is LoginSuccess {
  if (typeof body !== "object" || body === null || !("data" in body)) return false;
  const data = (body as { data: unknown }).data;
  return (
    typeof data === "object" &&
    data !== null &&
    typeof (data as { access_token?: unknown }).access_token === "string"
  );
}

/**
 * Log in through FastAPI and keep the access and refresh tokens in HttpOnly
 * cookies. Neither token is included in the response body.
 */
export async function POST(request: Request): Promise<NextResponse> {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-site request rejected" }, { status: 403 });
  }

  let credentials: unknown;
  try {
    credentials = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid request body" }, { status: 400 });
  }
  const { email, password } = (credentials ?? {}) as { email?: unknown; password?: unknown };
  if (typeof email !== "string" || typeof password !== "string") {
    return NextResponse.json({ detail: "Email and password are required" }, { status: 422 });
  }

  const result = await callBackend("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });

  if (result.status !== 200 || !isLoginSuccess(result.body)) {
    const status = result.status === 200 ? 502 : result.status;
    const body = result.status === 200 ? { detail: "Unexpected response from the authentication service" } : result.body;
    return NextResponse.json(body, { status, headers: { "Cache-Control": "no-store" } });
  }

  const { access_token, refresh_token, refresh_expires_at, user } = result.body.data;
  const response = NextResponse.json(
    { success: true, message: "Login successful", data: { user } },
    { headers: { "Cache-Control": "no-store" } },
  );
  storeSession(response, request, {
    accessToken: access_token,
    refreshToken: typeof refresh_token === "string" && typeof refresh_expires_at === "string" ? refresh_token : null,
    refreshExpiresAt: refresh_expires_at ?? "",
  });
  return response;
}
