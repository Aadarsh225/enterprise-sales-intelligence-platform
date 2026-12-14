import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { callBackend, isSameOrigin } from "@/lib/server/backend";
import { REFRESH_COOKIE, SESSION_COOKIE } from "@/lib/server/config";
import { clearSession, refreshSession } from "@/lib/server/refresh";
import { isTokenFresh } from "@/lib/server/session";

/**
 * End the session: tell FastAPI, which audits the sign-out and revokes the
 * refresh token, then delete both HttpOnly cookies. The backend call is best
 * effort; the cookies are deleted even if the API is unreachable or the access
 * token has already expired.
 */
export async function POST(request: Request): Promise<NextResponse> {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-site request rejected" }, { status: 403 });
  }
  const jar = await cookies();
  let token = jar.get(SESSION_COOKIE)?.value;
  let refreshToken = jar.get(REFRESH_COOKIE)?.value;
  if (!isTokenFresh(token) && refreshToken) {
    // The access token has expired: continue the session briefly so that the
    // sign-out is audited and the refresh token revoked.
    const session = await refreshSession(refreshToken);
    token = session?.accessToken;
    refreshToken = session?.refreshToken ?? refreshToken;
  }
  if (token) {
    await callBackend("/auth/logout", {
      method: "POST",
      token,
      body: refreshToken ? JSON.stringify({ refresh_token: refreshToken }) : undefined,
    });
  }
  const response = new NextResponse(null, { status: 204, headers: { "Cache-Control": "no-store" } });
  clearSession(response);
  return response;
}
