import { NextResponse } from "next/server";
import { locales } from "./lib/i18n/routing.mjs";

export function proxy(request) {
  // Keep the actual public host (NextURL normalizes loopback IPs to localhost).
  const url = new URL(request.url);
  url.host = request.headers.get("host") || url.host;
  const { pathname } = url;
  const first = pathname.split("/")[1];

  // English is canonical without a prefix, regardless of browser preferences.
  if (first === "en") {
    url.pathname = pathname.slice(3) || "/";
    return NextResponse.redirect(url, 308);
  }

  const locale = locales.includes(first) ? first : "en";
  if (locale === "en") url.pathname = `/en${pathname === "/" ? "" : pathname}`;
  const response = locale === "en" ? NextResponse.rewrite(url) : NextResponse.next();
  response.cookies.set("django_language", locale, {
    path: "/", sameSite: "lax", maxAge: 60 * 60 * 24 * 365,
    secure: request.nextUrl.protocol === "https:",
  });
  return response;
}

export const config = {
  matcher: ["/((?!api|accounts|_next|.*\\..*).*)"],
};
