import { NextResponse } from "next/server";
import { locales } from "./lib/i18n/routing.mjs";

export function proxy(request) {
  const first = request.nextUrl.pathname.split("/")[1];
  const locale = locales.includes(first) ? first : "en";
  const response = NextResponse.next();
  response.cookies.set("django_language", locale, {
    path: "/", sameSite: "lax", maxAge: 60 * 60 * 24 * 365,
    secure: request.nextUrl.protocol === "https:",
  });
  return response;
}

export const config = {
  matcher: ["/((?!api|accounts|_next|.*\\..*).*)"],
};
