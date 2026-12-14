import { NextResponse } from "next/server";

import { cookies } from "next/headers";

import { callBackend, isSameOrigin } from "@/lib/server/backend";
import { SESSION_COOKIE } from "@/lib/server/config";

/**
 * End the session: tell FastAPI so the sign-out is audited, then delete the
 * HttpOnly cookie. The backend call is best effort; the cookie is deleted even
 * if the API is unreachable or the token has already expired.
 */
export async function POST(request: Request): Promise<NextResponse> {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-site request rejected" }, { status: 403 });
  }
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (token) {
    await callBackend("/auth/logout", { method: "POST", token });
  }
  const response = new NextResponse(null, { status: 204, headers: { "Cache-Control": "no-store" } });
  response.cookies.delete(SESSION_COOKIE);
  return response;
}
