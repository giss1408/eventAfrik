import { NextRequest, NextResponse } from "next/server";

/**
 * Every response: a strict Content-Security-Policy with a per-request nonce, no framing, no sniffing.
 * Invitation and receipt addresses carry a secret in the URL: no Referer leaves the site, nothing is cached or indexed.
 */
export function proxy(req: NextRequest) {
  const nonce = btoa(crypto.randomUUID());
  const https = process.env.WEB_HTTPS === "1";
  const dev = process.env.NODE_ENV !== "production";
  const csp = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self'" + (dev ? " 'unsafe-inline'" : ""),
    "style-src-attr 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "worker-src 'self'",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    ...(https ? ["upgrade-insecure-requests"] : []),
  ].join("; ");

  const headers = new Headers(req.headers);
  headers.set("x-nonce", nonce);
  headers.set("content-security-policy", csp);
  const res = NextResponse.next({ request: { headers } });
  res.headers.set("Content-Security-Policy", csp);
  res.headers.set("X-Content-Type-Options", "nosniff");
  res.headers.set("X-Frame-Options", "DENY");
  res.headers.set("X-Robots-Tag", "noindex, nofollow");
  res.headers.set("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()");
  const secret = /^\/(i|r)\//.test(req.nextUrl.pathname);
  res.headers.set("Referrer-Policy", secret ? "no-referrer" : "strict-origin-when-cross-origin");
  if (secret) res.headers.set("Cache-Control", "private, no-store");
  if (https) res.headers.set("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
  return res;
}

export const config = {
  matcher: [{ source: "/((?!_next/static|_next/image|favicon.ico|sw.js).*)", missing: [{ type: "header", key: "next-router-prefetch" }] }],
};
