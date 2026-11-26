import "server-only";
import { headers } from "next/headers";
import { notFound } from "next/navigation";

const BASE = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** An answer from the API that is not 2xx. `message` is already French and fit for the guest; `detail` is the stable code. */
export class ApiError extends Error {
  constructor(public status: number, public detail: string, public userMessage?: string) {
    super(detail);
  }
}

async function clientIp(): Promise<string | undefined> {
  // The API rate-limits donors per address: it must see the guest's, not this server's. Caddy/Cloudflare set the header.
  const h = await headers();
  const xff = h.get("cf-connecting-ip") ?? h.get("x-forwarded-for");
  return xff?.split(",")[0]?.trim() || undefined;
}

async function call<T>(path: string, init: RequestInit & { json?: unknown; extra?: Record<string, string> } = {}): Promise<T> {
  const ip = init.method && init.method !== "GET" ? await clientIp() : undefined;
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      method: init.method ?? "GET",
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
      headers: { accept: "application/json", ...(init.json !== undefined ? { "content-type": "application/json" } : {}), ...(ip ? { "x-forwarded-for": ip } : {}), ...init.extra },
      body: init.json !== undefined ? JSON.stringify(init.json) : undefined,
    });
  } catch {
    throw new ApiError(503, "unreachable", "Le service ne répond pas pour le moment. Réessayez dans un instant.");
  }
  if (res.ok) return (res.status === 204 ? undefined : await res.json()) as T;
  let body: { detail?: unknown; message?: string } = {};
  try {
    body = await res.json();
  } catch {}
  throw new ApiError(res.status, typeof body.detail === "string" ? body.detail : "error", body.message);
}

/** For pages: a missing or draft resource is a 404 page, anything else is an error page. */
async function page<T>(path: string): Promise<T> {
  try {
    return await call<T>(path);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
}

const enc = encodeURIComponent;
import type { PublicTransfer } from "./direct";
import type { Deal } from "./org-types";
import type { Contributors, ContributionView, Invitation, PublicEvent } from "./types";

export const getEvent = (slug: string) => page<PublicEvent>(`/v1/public/events/${enc(slug)}`);
export const getContributors = (slug: string) => page<Contributors>(`/v1/public/events/${enc(slug)}/contributors?limit=30`);
export const getInvitation = (token: string) => page<Invitation>(`/v1/public/invitations/${enc(token)}`);
export const getContribution = (ref: string) => page<ContributionView>(`/v1/public/contributions/${enc(ref)}`);
export const getCalendar = async (slug: string): Promise<string> => {
  const res = await fetch(`${BASE}/v1/public/events/${enc(slug)}/calendar.ics`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
  if (!res.ok) notFound();
  return res.text();
};

export const postOpen = (token: string) => call<void>(`/v1/public/invitations/${enc(token)}/open`, { method: "POST" });
export const postClick = (token: string, target: string) => call<void>(`/v1/public/invitations/${enc(token)}/click`, { method: "POST", json: { target } });
export const postRsvp = (token: string, body: unknown) => call<{ rsvp: string; rsvp_party: number }>(`/v1/public/invitations/${enc(token)}/rsvp`, { method: "POST", json: body });
export const postContribution = (slug: string, body: unknown, idempotencyKey: string) =>
  call<ContributionView>(`/v1/public/events/${enc(slug)}/contributions`, { method: "POST", json: body, extra: { "idempotency-key": idempotencyKey } });
export const postSandboxSettle = (ref: string) => call<ContributionView>(`/v1/public/contributions/${enc(ref)}/sandbox-settle`, { method: "POST" });

export const getTransfer = (ref: string) => page<PublicTransfer>(`/v1/public/transfers/${enc(ref)}`);
export const postDeclareTransfer = (ref: string, txn_id: string | null) => call<PublicTransfer>(`/v1/public/transfers/${enc(ref)}/declare`, { method: "POST", json: { txn_id } });

export const getDeal = (token: string) => page<Deal>(`/v1/public/deals/${enc(token)}`);
export const postAcceptDeal = (token: string, name: string) => call<Deal>(`/v1/public/deals/${enc(token)}/accept`, { method: "POST", json: { name } });
export const postDeclineDeal = (token: string) => call<Deal>(`/v1/public/deals/${enc(token)}/decline`, { method: "POST" });
export const postPayDeal = (token: string, kind: "deposit" | "balance", idempotencyKey: string, direct: { operator?: string; payer_phone?: string } = {}) =>
  call<{ ref: string; status: string; amount_xof: number; pay_url: string | null; direct?: boolean }>(`/v1/public/deals/${enc(token)}/pay`, { method: "POST", json: { kind, ...direct }, extra: { "idempotency-key": idempotencyKey } });
export interface DealPayment { ref: string; status: "pending" | "succeeded" | "failed" | "expired" | "disputed"; amount_xof: number; kind: string; invoice_number: string; vendor: string; paid_at: string | null; receipt_number: string | null }
export const getDealPayment = (ref: string) => call<DealPayment>(`/v1/public/invoice-payments/${enc(ref)}`).catch(() => null);
export const postSandboxSettleDeal = (ref: string) => call<DealPayment>(`/v1/public/invoice-payments/${enc(ref)}/sandbox-settle`, { method: "POST" });
