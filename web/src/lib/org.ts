import "server-only";
import { cache } from "react";
import { cookies, headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { COOKIE_AT, authCall, claims } from "./auth-core";
import type { Me, OrgEvent, Role, Vendor } from "./org-types";

const BASE = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class OrgError extends Error {
  constructor(public status: number, public detail: string, public userMessage?: string) {
    super(detail);
  }
}

/** Messages for the answers of the API that have no French text of their own. */
const MESSAGES: Record<string, string> = {
  step_up_required: "Pour votre sécurité, confirmez avec votre mot de passe.",
  session_ended: "Votre session a pris fin. Reconnectez-vous.",
  forbidden_role: "Votre rôle ne permet pas cette action.",
  event_suspended: "Cet événement est suspendu par l'équipe eventAfrik.",
  insufficient_balance: "Le solde disponible ne couvre pas ce montant.",
  already_signed: "Cette signature est déjà enregistrée.",
  not_pending: "Cette demande n'est plus en attente.",
  member_or_role_taken: "Ce numéro est déjà au comité, ou ce rôle est déjà attribué.",
  guest_limit: "Une liste est limitée à 2000 invités.",
  too_many_sessions: "Un événement compte au plus 12 cérémonies.",
  needs_date_or_session: "Ajoutez une date ou au moins une cérémonie avant de publier.",
  validation_error: "Certaines informations ne sont pas valides. Vérifiez les champs.",
  unreachable: "Le service ne répond pas pour le moment. Réessayez dans un instant.",
};

export async function accessToken(): Promise<string | undefined> {
  return (await cookies()).get(COOKIE_AT)?.value;
}

async function clientIp(): Promise<string | undefined> {
  const h = await headers();
  return (h.get("cf-connecting-ip") ?? h.get("x-forwarded-for") ?? "").split(",")[0]?.trim() || undefined;
}

export async function org<T>(path: string, init: { method?: string; json?: unknown; token?: string } = {}): Promise<T> {
  const token = init.token ?? (await accessToken());
  if (!token) redirect("/connexion");
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      method: init.method ?? "GET",
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
      headers: { accept: "application/json", authorization: `Bearer ${token}`, ...(init.json !== undefined ? { "content-type": "application/json" } : {}), ...(init.method && init.method !== "GET" ? { "x-forwarded-for": (await clientIp()) ?? "" } : {}) },
      body: init.json !== undefined ? JSON.stringify(init.json) : undefined,
    });
  } catch {
    throw new OrgError(503, "unreachable", MESSAGES.unreachable);
  }
  if (res.ok) return (res.status === 204 ? undefined : await res.json()) as T;
  let body: { detail?: unknown; message?: string } = {};
  try {
    body = await res.json();
  } catch {}
  const detail = typeof body.detail === "string" ? body.detail : "error";
  throw new OrgError(res.status, detail, body.message ?? MESSAGES[detail] ?? (res.status === 422 ? MESSAGES.validation_error : undefined));
}

/** In a page: a stranger's or unknown event is a 404 page, an ended session sends back to the login. */
export async function orgPage<T>(path: string): Promise<T> {
  try {
    return await org<T>(path);
  } catch (e) {
    if (e instanceof OrgError) {
      if (e.status === 401) redirect("/connexion");
      if (e.status === 404 || e.status === 422) notFound();
      if (e.detail === "password_change_required") redirect("/app/mot-de-passe");
    }
    throw e;
  }
}

/** Sign-in state for a dashboard page: who, and whether she must choose a new password first. */
export async function requireSession(allowPasswordChange = false) {
  const token = await accessToken();
  const c = claims(token);
  if (!c) redirect("/connexion");
  if (c.mcp && !allowPasswordChange) redirect("/app/mot-de-passe");
  return c;
}

export const getMe = cache(() => orgPage<Me>("/v1/me"));
/** Her own vendor profile, or null when she has none yet (that is the normal first visit, not an error). */
export const getMyVendor = cache(async (): Promise<Vendor | null> => {
  try {
    return await org<Vendor>("/v1/vendor/me");
  } catch (e) {
    if (e instanceof OrgError && e.status === 404) return null;
    if (e instanceof OrgError && e.status === 401) redirect("/connexion");
    throw e;
  }
});
export const getEvent = cache((id: number) => orgPage<OrgEvent>(`/v1/events/${id}`));

export const parseId = (raw: string): number => {
  if (!/^\d{1,9}$/.test(raw)) notFound();
  return Number(raw);
};

export const CAN = {
  edit: (r: Role | null) => r === "owner" || r === "lead",
  guests: (r: Role | null) => r === "owner" || r === "lead" || r === "member",
  money: (r: Role | null) => r === "owner" || r === "lead" || r === "treasurer",
  owner: (r: Role | null) => r === "owner",
};

/**
 * Money actions: prove the password again at auth first (a new access token for the same session replaces the cookie), then act.
 * A stolen session alone cannot move money.
 */
export async function stepUp(password: string): Promise<{ ok: true; token: string; expiresIn: number } | { ok: false; error: string }> {
  const token = await accessToken();
  if (!token) return { ok: false, error: "Votre session a pris fin. Reconnectez-vous." };
  if (!password) return { ok: false, error: "Saisissez votre mot de passe pour confirmer." };
  try {
    const out = await authCall<{ access_token: string; expires_in: number }>("/v1/step-up", { json: { password }, token, ip: await clientIp() });
    return { ok: true, token: out.access_token, expiresIn: out.expires_in };
  } catch (e) {
    const code = (e as { code?: string }).code;
    if (code === "invalid_credentials") return { ok: false, error: "Mot de passe incorrect." };
    if (code === "login_locked" || code === "rate_limited") return { ok: false, error: "Trop d'essais. Patientez quelques minutes." };
    return { ok: false, error: "Votre session a pris fin. Reconnectez-vous." };
  }
}
