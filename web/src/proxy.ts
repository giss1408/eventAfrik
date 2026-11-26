import { NextRequest, NextResponse } from "next/server";
import { areaOf } from "@/lib/areas";
import { RT_DAYS, AuthError, cookieOptions, refreshTokens, type Tokens } from "@/lib/auth-core";

// A refresh token can be used once: auth ends the whole session when one is used twice. Several requests of one page (document, RSC, actions)
// can arrive together with the same expired access cookie, so they share ONE refresh call. One site process, so this map is enough.
const inflight = new Map<string, Promise<Tokens | null>>();

function refreshOnce(rt: string, ip?: string): Promise<Tokens | null> {
  let p = inflight.get(rt);
  if (!p) {
    p = refreshTokens(rt, ip)
      .catch((e) => {
        if (e instanceof AuthError && e.status < 500) return null; // the session is over
        throw e;
      })
      .finally(() => setTimeout(() => inflight.delete(rt), 15_000)); // late arrivals of the same burst reuse the answer
    inflight.set(rt, p);
  }
  return p;
}

function withCookie(headers: Headers, name: string, value: string | null) {
  const kept = (headers.get("cookie") ?? "").split(/;\s*/).filter((c) => c && !c.startsWith(name + "="));
  if (value !== null) kept.push(`${name}=${value}`);
  headers.set("cookie", kept.join("; "));
}

/**
 * Every response: a strict Content-Security-Policy with a per-request nonce, no framing, no sniffing.
 * Invitation, receipt and dashboard addresses are private: no Referer leaves the site, nothing is cached or indexed.
 * Dashboard requests also renew the login (see refreshOnce) before the page is drawn.
 */
export async function proxy(req: NextRequest) {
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
    "media-src 'self'",
    "connect-src 'self'",
    "worker-src 'self'",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    ...(https ? ["upgrade-insecure-requests"] : []),
  ].join("; ");

  const path = req.nextUrl.pathname;
  const headers = new Headers(req.headers);
  headers.set("x-nonce", nonce);
  headers.set("content-security-policy", csp);

  let renewed: Tokens | null = null;
  let ended = false;
  const area = areaOf(path); // organizer or team: each renews its own session
  if (area) {
    const at = req.cookies.get(area.at)?.value;
    const rt = req.cookies.get(area.rt)?.value;
    if (!at && rt) {
      const ip = (req.headers.get("cf-connecting-ip") ?? req.headers.get("x-forwarded-for") ?? "").split(",")[0]?.trim() || undefined;
      try {
        renewed = await refreshOnce(rt, ip);
        ended = renewed === null; // auth said the session is over
      } catch {
        /* auth is down: keep the cookies, the page says so */
      }
      if (renewed) {
        withCookie(headers, area.at, renewed.access_token);
        withCookie(headers, area.rt, renewed.refresh_token);
      } else if (ended) {
        withCookie(headers, area.at, null);
        withCookie(headers, area.rt, null);
      }
    }
  }

  const res = NextResponse.next({ request: { headers } });
  if (area && renewed) {
    res.cookies.set(area.at, renewed.access_token, cookieOptions(Math.max(30, renewed.expires_in - 15), area.root));
    res.cookies.set(area.rt, renewed.refresh_token, cookieOptions(RT_DAYS * 86400, area.root));
  }
  if (area && ended) {
    res.cookies.set(area.at, "", cookieOptions(0, area.root));
    res.cookies.set(area.rt, "", cookieOptions(0, area.root));
  }
  res.headers.set("Content-Security-Policy", csp);
  res.headers.set("X-Content-Type-Options", "nosniff");
  res.headers.set("X-Frame-Options", "DENY");
  res.headers.set("X-Robots-Tag", "noindex, nofollow");
  res.headers.set("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()");
  const secret = /^\/(i|r|d|p|equipe|app|connexion|inscription|activation|mot-de-passe)(\/|$)/.test(path);
  res.headers.set("Referrer-Policy", secret ? "no-referrer" : "strict-origin-when-cross-origin");
  if (secret) res.headers.set("Cache-Control", "private, no-store");
  if (https) res.headers.set("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
  return res;
}

export const config = {
  matcher: [{ source: "/((?!_next/static|_next/image|favicon.ico|icon.svg|sw.js).*)", missing: [{ type: "header", key: "next-router-prefetch" }] }],
};
