import { type NextRequest, NextResponse } from "next/server";

import { REFRESH_COOKIE, REFRESH_MARGIN_SECONDS, SESSION_COOKIE } from "@/lib/server/config";
import { clearSession, refreshSession, storeSession, type RefreshedSession } from "@/lib/server/refresh";
import { isTokenFresh } from "@/lib/server/session";

const LOGIN_PATH = "/login";
// Pages for signed-out visitors; signed-in users are sent to the dashboard.
const PUBLIC_PATHS = new Set([LOGIN_PATH, "/register"]);

/**
 * Route protection: pages require a session cookie holding an unexpired
 * token, and signed-in users skip the login page.
 *
 * When the access token has expired (or is about to) and a refresh cookie is
 * present, the session is continued with FastAPI's POST /auth/refresh and the
 * new tokens are stored before the page loads. This is the only network call
 * made here. The backend still verifies the token on every API call, and
 * /auth/me confirms the session when the app loads.
 */
export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;

  let refreshed: RefreshedSession | null = null;
  if (!isTokenFresh(token, Date.now(), REFRESH_MARGIN_SECONDS) && refreshToken) {
    refreshed = await refreshSession(refreshToken);
  }
  const signedIn = refreshed !== null || isTokenFresh(token);

  let response: NextResponse;
  if (PUBLIC_PATHS.has(pathname)) {
    response = signedIn ? NextResponse.redirect(new URL("/", request.url)) : NextResponse.next();
  } else if (!signedIn) {
    const loginUrl = new URL(LOGIN_PATH, request.url);
    loginUrl.searchParams.set("next", `${pathname}${search}`);
    if (token || refreshToken) loginUrl.searchParams.set("reason", "expired");
    response = NextResponse.redirect(loginUrl);
  } else {
    response = NextResponse.next();
  }

  if (refreshed) {
    storeSession(response, request, refreshed);
  } else if (!signedIn && (token || refreshToken)) {
    // The session is over: remove both cookies.
    clearSession(response);
  }
  return response;
}

export const config = {
  // Everything except API routes, Next.js assets and static files.
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)"],
};
