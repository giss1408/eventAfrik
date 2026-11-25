// Talks to the platform `auth` service over the private network. No "server-only" import: the proxy uses it too.
const AUTH = (process.env.AUTH_URL ?? "http://localhost:8001").replace(/\/$/, "");
export const PRODUCT = "eventafrik";
export const APP = "organizer";

export class AuthError extends Error {
  constructor(public status: number, public code: string, public detail?: string) {
    super(code);
  }
}

export interface Tokens {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  must_change_password: boolean;
}

/** What a person sees for each answer of auth. Never says which of number or password was wrong. */
const MESSAGES: Record<string, string> = {
  invalid_credentials: "Numéro ou mot de passe incorrect.",
  not_activated: "Ce numéro n'est pas encore activé. Saisissez le code reçu sur WhatsApp.",
  login_locked: "Trop d'essais. Patientez quelques minutes avant de réessayer.",
  rate_limited: "Trop de demandes. Patientez quelques minutes avant de réessayer.",
  reset_rate_limited: "Une demande a déjà été faite. Patientez avant d'en faire une autre.",
  activation_locked: "Trop de codes erronés. Demandez un nouveau code à l'équipe eventAfrik.",
  account_blocked: "Ce compte est suspendu. Contactez l'équipe eventAfrik.",
  no_access_to_app: "Ce compte n'a pas accès à l'espace organisateur.",
  registration_closed: "Les inscriptions sont fermées pour le moment.",
  phone_taken: "Ce numéro a déjà un compte. Connectez-vous ou demandez un nouveau mot de passe.",
  consent_required: "Vous devez accepter les conditions pour créer un compte.",
  wrong_activation_code: "Ce code n'est pas bon. Vérifiez-le ou demandez-en un nouveau.",
  no_activation_code: "Aucun code en attente pour ce numéro. Demandez-en un à l'équipe eventAfrik.",
  already_active: "Ce compte est déjà activé. Vous pouvez vous connecter.",
  weak_password: "Choisissez un mot de passe plus solide : au moins 8 caractères, difficile à deviner, sans votre numéro.",
  invalid_phone: "Ce numéro n'est pas valide. Exemple : 07 01 02 03 04.",
  temp_password_expired: "Ce mot de passe provisoire a expiré. Demandez-en un nouveau.",
  session_expired: "Votre session a expiré. Reconnectez-vous.",
  invalid_token: "Votre session a expiré. Reconnectez-vous.",
  validation_error: "Vérifiez les informations saisies.",
};
export const authMessage = (code: string, detail?: string) => MESSAGES[code] ?? (code === "weak_password" && detail ? detail : "Une erreur est survenue. Réessayez dans un instant.");

export async function authCall<T>(path: string, opts: { json?: unknown; token?: string; ip?: string } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(AUTH + path, {
      method: "POST",
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
      headers: { "content-type": "application/json", accept: "application/json", ...(opts.token ? { authorization: `Bearer ${opts.token}` } : {}), ...(opts.ip ? { "x-forwarded-for": opts.ip } : {}) },
      body: JSON.stringify(opts.json ?? {}),
    });
  } catch {
    throw new AuthError(503, "unreachable", "Le service de connexion ne répond pas. Réessayez dans un instant.");
  }
  if (res.ok) return (res.status === 204 || res.status === 202 ? ({} as T) : await res.json()) as T;
  let body: { detail?: string; message?: string } = {};
  try {
    body = await res.json();
  } catch {}
  throw new AuthError(res.status, typeof body.detail === "string" ? body.detail : "error", body.message);
}

export const refreshTokens = (refresh_token: string, ip?: string) => authCall<Tokens>("/v1/refresh", { json: { refresh_token }, ip });

/** Decode (not verify: the API verifies) what the UI needs to decide where to send someone. */
export function claims(token: string | undefined): { exp: number; mcp: boolean; sub: string } | null {
  try {
    const p = JSON.parse(Buffer.from(token!.split(".")[1]!, "base64url").toString("utf8"));
    return { exp: Number(p.exp), mcp: !!p.mcp, sub: String(p.sub) };
  } catch {
    return null;
  }
}

export const COOKIE_AT = "ea_at";
export const COOKIE_RT = "ea_rt";
export const COOKIE_PENDING = "ea_pending";
export const RT_DAYS = 30;

export function cookieOptions(maxAge: number, path = "/app") {
  return { httpOnly: true, sameSite: "lax" as const, secure: process.env.WEB_HTTPS === "1", path, maxAge };
}
