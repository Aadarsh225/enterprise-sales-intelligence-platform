import { NextResponse } from "next/server";

import { isSameOrigin } from "@/lib/server/backend";
import { SESSION_COOKIE } from "@/lib/server/config";

/** End the session by deleting the HttpOnly cookie. */
export async function POST(request: Request): Promise<NextResponse> {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-site request rejected" }, { status: 403 });
  }
  const response = new NextResponse(null, { status: 204, headers: { "Cache-Control": "no-store" } });
  response.cookies.delete(SESSION_COOKIE);
  return response;
}
