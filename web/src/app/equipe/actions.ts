"use server";

import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { AREAS, parsePrice } from "@/lib/areas";
import { AuthError, PRODUCT, RT_DAYS, authCall, authMessage, cookieOptions, type Tokens } from "@/lib/auth-core";
import type { FormState } from "@/lib/form-state";
import { OrgError, org } from "@/lib/org";
import { teamToken } from "@/lib/team";

const { team: AREA } = AREAS;
const ID = /^\d{1,9}$/;
const REF = /^[A-Z2-9]{8,20}$/;
const CODE = /^\d{6}$/;
const OPERATORS = ["wave", "orange", "mtn", "moov"];
const str = (v: FormDataEntryValue | null, max: number) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, max) : "");

const MESSAGES: Record<string, string> = {
  invalid_credentials: "Identifiant ou mot de passe incorrect.",
  invalid_totp: "Code incorrect ou déjà utilisé. Attendez le code suivant de votre application d'authentification.",
  totp_not_set_up: "Aucune application d'authentification n'est enregistrée pour ce compte.",
  no_access_to_app: "Ce compte n'a pas accès à l'espace équipe.",
};
const authError = (e: unknown): FormState => {
  if (e instanceof AuthError) return { error: MESSAGES[e.code] ?? authMessage(e.code, e.detail) };
  throw e;
};

async function ip() {
  const h = await headers();
  return (h.get("cf-connecting-ip") ?? h.get("x-forwarded-for") ?? "").split(",")[0]?.trim() || undefined;
}

async function setAccess(token: string, expiresIn: number) {
  (await cookies()).set(AREA.at, token, cookieOptions(Math.max(30, expiresIn - 15), AREA.root));
}

async function endSession() {
  const jar = await cookies();
  jar.set(AREA.at, "", cookieOptions(0, AREA.root));
  jar.set(AREA.rt, "", cookieOptions(0, AREA.root));
}

export async function teamLoginAction(_prev: FormState, form: FormData): Promise<FormState> {
  const who = str(form.get("identifier"), 254);
  const password = str(form.get("password"), 200);
  const totp = str(form.get("code"), 6);
  const fields = { identifier: who };
  if (!who || !password || !CODE.test(totp)) return { error: "Saisissez votre identifiant, votre mot de passe et le code à 6 chiffres.", fields };
  let t: Tokens;
  try {
    t = await authCall<Tokens>("/v1/login", { json: { ...(who.includes("@") ? { email: who } : { phone: who }), password, totp, product: PRODUCT, app: "admin" }, ip: await ip() });
  } catch (e) {
    return { ...authError(e), fields };
  }
  await setAccess(t.access_token, t.expires_in);
  (await cookies()).set(AREA.rt, t.refresh_token, cookieOptions(RT_DAYS * 86400, AREA.root));
  redirect(t.must_change_password ? "/equipe/mot-de-passe" : "/equipe");
}

export async function teamLogoutAction(): Promise<void> {
  const rt = (await cookies()).get(AREA.rt)?.value;
  if (rt) await authCall("/v1/logout", { json: { refresh_token: rt } }).catch(() => {});
  await endSession();
  redirect("/equipe/connexion?out=1");
}

export async function teamPasswordAction(_prev: FormState, form: FormData): Promise<FormState> {
  const current = str(form.get("current"), 200);
  const next = str(form.get("next"), 200);
  if (next !== str(form.get("again"), 200)) return { error: "Les deux nouveaux mots de passe ne sont pas identiques." };
  if (next.length < 8) return { error: authMessage("weak_password") };
  const token = await teamToken();
  if (!token) redirect("/equipe/connexion");
  try {
    await authCall("/v1/password/change", { json: { current_password: current, new_password: next }, token, ip: await ip() });
  } catch (e) {
    return authError(e);
  }
  await endSession(); // the old token still says "must change": sign in again with the new password
  redirect("/equipe/connexion?out=1");
}

/** Password and a new authenticator code open changes for five minutes (the API checks every change on its own). */
export async function teamUnlockAction(_prev: FormState, form: FormData): Promise<FormState> {
  const password = str(form.get("password"), 200);
  const totp = str(form.get("code"), 6);
  if (!password || !CODE.test(totp)) return { error: "Saisissez votre mot de passe et le code à 6 chiffres." };
  const token = await teamToken();
  if (!token) redirect("/equipe/connexion");
  try {
    const out = await authCall<{ access_token: string; expires_in: number }>("/v1/step-up", { json: { password, totp }, token, ip: await ip() });
    await setAccess(out.access_token, out.expires_in);
  } catch (e) {
    return authError(e);
  }
  revalidatePath("/equipe");
  return { ok: true };
}

async function change(path: string, init: { method?: string; json?: unknown }, notice: string): Promise<FormState> {
  const token = await teamToken();
  if (!token) redirect("/equipe/connexion");
  try {
    await org(path, { method: "POST", ...init, token });
  } catch (e) {
    if (e instanceof OrgError) return { error: e.detail === "step_up_required" ? "Confirmez d'abord votre identité (en haut de la page), puis recommencez." : (e.userMessage ?? "L'opération n'a pas pu aboutir. Réessayez.") };
    throw e;
  }
  revalidatePath("/equipe");
  return { ok: true, notice };
}

export async function savePricesAction(_prev: FormState, form: FormData): Promise<FormState> {
  const event = parsePrice(form.get("event"));
  const vendor = parsePrice(form.get("vendor"));
  const fields = { event: str(form.get("event"), 12), vendor: str(form.get("vendor"), 12) };
  if (event === null || vendor === null) return { error: "Indiquez les deux prix en FCFA, sans virgule (0 pour gratuit, 10 000 000 au plus).", fields };
  const out = await change("/v1/admin/prices", { method: "PUT", json: { event_fee_xof: event, vendor_monthly_fee_xof: vendor } }, "Prix enregistrés.");
  return out.ok ? out : { ...out, fields };
}

export async function addPlatformWalletAction(_prev: FormState, form: FormData): Promise<FormState> {
  const json = { operator: str(form.get("operator"), 8), number: str(form.get("number"), 30), holder_name: str(form.get("holder"), 80) };
  if (!OPERATORS.includes(json.operator) || !json.number || json.holder_name.length < 2) return { error: "Indiquez l'opérateur, le numéro et le nom affiché par l'opérateur." };
  return change("/v1/admin/wallets", { json }, "Numéro enregistré.");
}

export async function removePlatformWalletAction(id: number, _prev: FormState, _form: FormData): Promise<FormState> {
  if (!ID.test(String(id))) return { error: "Demande non valide." };
  return change(`/v1/admin/wallets/${id}`, { method: "DELETE" }, "Numéro retiré.");
}

export async function decideFeeAction(ref: string, what: "confirm" | "not-received", _prev: FormState, _form: FormData): Promise<FormState> {
  if (!REF.test(ref) || !["confirm", "not-received"].includes(what)) return { error: "Demande non valide." };
  return change(`/v1/admin/fees/${ref}/${what}`, {}, what === "confirm" ? "Paiement confirmé." : "Noté : la personne est invitée à vérifier.");
}
