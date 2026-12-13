import { type NextRequest, NextResponse } from "next/server";

import { SESSION_COOKIE } from "@/lib/server/config";
import { isTokenFresh } from "@/lib/server/session";

const LOGIN_PATH = "/login";
// Pages for signed-out visitors; signed-in users are sent to the dashboard.
const PUBLIC_PATHS = new Set([LOGIN_PATH, "/register"]);

/**
 * Optimistic route protection (no network calls): pages require a session
 * cookie holding an unexpired token, and signed-in users skip the login page.
 * The backend verifies the token on every API call; /auth/me confirms the
 * session when the app loads.
 */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  const signedIn = isTokenFresh(token);

  if (PUBLIC_PATHS.has(pathname)) {
    return signedIn ? NextResponse.redirect(new URL("/", request.url)) : NextResponse.next();
  }

  if (!signedIn) {
    const loginUrl = new URL(LOGIN_PATH, request.url);
    loginUrl.searchParams.set("next", `${pathname}${search}`);
    if (token) loginUrl.searchParams.set("reason", "expired");
    const response = NextResponse.redirect(loginUrl);
    if (token) response.cookies.delete(SESSION_COOKIE);
    return response;
  }

  return NextResponse.next();
}

export const config = {
  // Everything except API routes, Next.js assets and static files.
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)"],
};
