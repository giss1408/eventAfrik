"use server";

import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { APP, AuthError, COOKIE_AT, COOKIE_PENDING, COOKIE_RT, PRODUCT, RT_DAYS, authCall, authMessage, cookieOptions, type Tokens } from "@/lib/auth-core";
import type { FormState } from "@/lib/form-state";
import { safeNext } from "@/lib/next-path";

const str = (v: FormDataEntryValue | null, max: number) => (typeof v === "string" ? v.trim().slice(0, max) : "");

async function ip() {
  const h = await headers();
  return (h.get("cf-connecting-ip") ?? h.get("x-forwarded-for") ?? "").split(",")[0]?.trim() || undefined;
}

async function setSession(t: Tokens) {
  const jar = await cookies();
  jar.set(COOKIE_AT, t.access_token, cookieOptions(Math.max(30, t.expires_in - 15)));
  jar.set(COOKIE_RT, t.refresh_token, cookieOptions(RT_DAYS * 86400));
}

async function endSession() {
  const jar = await cookies();
  jar.set(COOKIE_AT, "", cookieOptions(0));
  jar.set(COOKIE_RT, "", cookieOptions(0));
}

function fail(e: unknown): FormState {
  if (e instanceof AuthError) return { error: authMessage(e.code, e.detail) };
  throw e;
}

export async function loginAction(next: string, _prev: FormState, form: FormData): Promise<FormState> {
  const phone = str(form.get("phone"), 30);
  const password = str(form.get("password"), 200);
  if (!phone || !password) return { error: "Saisissez votre numéro et votre mot de passe.", fields: { phone } };
  let tokens: Tokens;
  try {
    tokens = await authCall<Tokens>("/v1/login", { json: { phone, password, product: PRODUCT, app: APP }, ip: await ip() });
  } catch (e) {
    return { ...fail(e), fields: { phone } };
  }
  await setSession(tokens);
  redirect(tokens.must_change_password ? "/app/mot-de-passe" : safeNext(next));
}

export async function registerAction(_prev: FormState, form: FormData): Promise<FormState> {
  const phone = str(form.get("phone"), 30);
  const name = str(form.get("name"), 80);
  const password = str(form.get("password"), 200);
  const fields = { phone, name };
  if (name.length < 2) return { error: "Indiquez votre nom.", fields };
  if (password.length < 8) return { error: authMessage("weak_password"), fields };
  if (form.get("consent") !== "on") return { error: authMessage("consent_required"), fields };
  try {
    await authCall("/v1/register", { json: { phone, password, display_name: name, product: PRODUCT, consent: true }, ip: await ip() });
  } catch (e) {
    return { ...fail(e), fields };
  }
  // the number is kept for ten minutes in a cookie so the next page does not ask for it again (never in the address)
  (await cookies()).set(COOKIE_PENDING, phone, cookieOptions(600, "/activation"));
  redirect("/activation");
}

export async function activateAction(_prev: FormState, form: FormData): Promise<FormState> {
  const jar = await cookies();
  const phone = str(form.get("phone"), 30) || jar.get(COOKIE_PENDING)?.value || "";
  const code = str(form.get("code"), 6);
  if (!/^\d{6}$/.test(code)) return { error: "Le code compte 6 chiffres.", fields: { phone } };
  try {
    await authCall("/v1/activate", { json: { phone, code }, ip: await ip() });
  } catch (e) {
    return { ...fail(e), fields: { phone } };
  }
  jar.set(COOKIE_PENDING, "", cookieOptions(0, "/activation"));
  redirect("/connexion?ok=active");
}

export async function resetRequestAction(_prev: FormState, form: FormData): Promise<FormState> {
  const phone = str(form.get("phone"), 30);
  if (!phone) return { error: "Saisissez votre numéro." };
  try {
    await authCall("/v1/password/reset-request", { json: { phone, product: PRODUCT }, ip: await ip() });
  } catch (e) {
    if (e instanceof AuthError && e.code === "invalid_phone") return { error: authMessage("invalid_phone"), fields: { phone } };
    if (e instanceof AuthError && e.code === "reset_rate_limited") return { error: authMessage(e.code), fields: { phone } };
    if (!(e instanceof AuthError)) throw e;
  }
  // the same answer for every number: nobody can find out who has an account
  return { ok: true, notice: "Si ce numéro a un compte, l'équipe eventAfrik va vous envoyer un mot de passe provisoire sur WhatsApp." };
}

export async function changePasswordAction(_prev: FormState, form: FormData): Promise<FormState> {
  const current = str(form.get("current"), 200);
  const next = str(form.get("next"), 200);
  if (next !== str(form.get("again"), 200)) return { error: "Les deux nouveaux mots de passe ne sont pas identiques." };
  if (next.length < 8) return { error: authMessage("weak_password") };
  const token = (await cookies()).get(COOKIE_AT)?.value;
  if (!token) redirect("/connexion");
  try {
    await authCall("/v1/password/change", { json: { current_password: current, new_password: next }, token, ip: await ip() });
  } catch (e) {
    return fail(e);
  }
  await endSession(); // the old token still says "must change": sign in again with the new password
  redirect("/connexion?ok=password");
}

export async function logoutAction(): Promise<void> {
  const rt = (await cookies()).get(COOKIE_RT)?.value;
  if (rt) await authCall("/v1/logout", { json: { refresh_token: rt } }).catch(() => {});
  await endSession();
  redirect("/connexion?out=1");
}
