import { NextResponse, type NextRequest } from "next/server";

// Optimistic check only: no session cookie → send to sign-in. The API is the real gate.
const SESSION_COOKIE = "__Host-session";

export function proxy(request: NextRequest) {
  if (!request.cookies.has(SESSION_COOKIE)) {
    const url = request.nextUrl.clone();
    const next = request.nextUrl.pathname + request.nextUrl.search;
    url.pathname = "/login";
    url.search = `?next=${encodeURIComponent(next)}`;
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/app/:path*", "/b/:path*", "/onboarding/:path*", "/account/:path*"],
};
