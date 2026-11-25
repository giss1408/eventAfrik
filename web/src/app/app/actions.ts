"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { COOKIE_AT, cookieOptions } from "@/lib/auth-core";
import type { FormState } from "@/lib/form-state";
import { OrgError, org, stepUp } from "@/lib/org";
import { localToIso, parseGuestLines, parsePin } from "@/lib/parse";
import type { OrgEvent } from "@/lib/org-types";

const str = (v: FormDataEntryValue | null, max: number) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, max) : "");
const opt = (v: FormDataEntryValue | null, max: number) => str(v, max) || null;
const INT = /^\d{1,12}$/;
const ID = /^\d{1,9}$/;

function fail(e: unknown): FormState {
  if (e instanceof OrgError) return { error: e.userMessage ?? "L'opération n'a pas pu aboutir. Vérifiez les informations et réessayez." };
  throw e;
}
const touch = (id: number | string) => revalidatePath(`/app/evenements/${id}`, "layout");
const num = (v: FormDataEntryValue | null) => {
  const s = str(v, 16).replace(/[\s  ]/g, "");
  return INT.test(s) ? Number(s) : null;
};

// ---- profile -------------------------------------------------------------------------------------------------------------------------

export async function profileAction(_prev: FormState, form: FormData): Promise<FormState> {
  const name = str(form.get("name"), 80);
  if (name.length < 2) return { error: "Indiquez votre nom (2 lettres au moins)." };
  try {
    await org("/v1/me", { method: "PUT", json: { display_name: name } });
  } catch (e) {
    return fail(e);
  }
  revalidatePath("/app", "layout");
  return { ok: true, notice: "Votre nom est enregistré." };
}

// ---- events --------------------------------------------------------------------------------------------------------------------------

function eventBody(form: FormData, creating: boolean) {
  const kind = str(form.get("kind"), 12);
  const body: Record<string, unknown> = {
    title: str(form.get("title"), 120),
    host_names: str(form.get("host_names"), 160),
    description: opt(form.get("description"), 2000),
    city: opt(form.get("city"), 80),
    starts_on: opt(form.get("starts_on"), 10),
    cagnotte_enabled: form.get("cagnotte_enabled") === "on",
    show_total_public: form.get("show_total_public") === "on",
  };
  const tpl = str(form.get("card_template"), 16);
  if (tpl) body.card_template = tpl;
  const music = str(form.get("music"), 16);
  if (music) body.music = music;
  else if (!creating) body.clear_music = true; // a form that says "silence" switches the music off
  if (kind === "funeral" || form.has("death_date")) body.death_date = opt(form.get("death_date"), 10);
  const goal = num(form.get("goal"));
  body.cagnotte_goal_xof = kind === "funeral" ? null : goal;
  if (creating) {
    body.kind = kind;
    body.country = str(form.get("country"), 2) || "CI";
    for (const k of ["description", "city", "starts_on", "death_date", "cagnotte_goal_xof"]) if (body[k] === null) delete body[k]; // creation: omit what is empty
  }
  return body;
}

export async function createEventAction(_prev: FormState, form: FormData): Promise<FormState> {
  const body = eventBody(form, true);
  if (!["wedding", "baptism", "ceremony", "funeral", "corporate"].includes(String(body.kind))) return { error: "Choisissez le type d'événement." };
  if (String(body.title).length < 3) return { error: "Donnez un titre à l'événement (3 lettres au moins)." };
  if (String(body.host_names).length < 2) return { error: body.kind === "funeral" ? "Indiquez le nom de la personne défunte." : "Indiquez les noms des organisateurs." };
  let ev: OrgEvent;
  try {
    ev = await org<OrgEvent>("/v1/events", { method: "POST", json: body });
  } catch (e) {
    return fail(e);
  }
  redirect(`/app/evenements/${ev.id}/programme?nouveau=1`);
}

export async function updateEventAction(id: number, _prev: FormState, form: FormData): Promise<FormState> {
  const body = eventBody(form, false);
  if (String(body.title).length < 3 || String(body.host_names).length < 2) return { error: "Le titre et les noms ne peuvent pas être vides." };
  try {
    await org(`/v1/events/${id}`, { method: "PATCH", json: body });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true, notice: "Modifications enregistrées." };
}

export async function publishAction(id: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/events/${id}/publish`, { method: "POST" });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true, notice: "La page est en ligne." };
}

export async function closeEventAction(id: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/events/${id}/close`, { method: "POST" });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true, notice: "L'événement est clos : plus de réponses ni de contributions." };
}

// ---- programme -----------------------------------------------------------------------------------------------------------------------

function sessionBody(form: FormData, country: string): { body?: Record<string, unknown>; error?: string } {
  const starts = localToIso(str(form.get("starts_at"), 16), country);
  if (!starts) return { error: "Indiquez la date et l'heure de début." };
  const endsRaw = str(form.get("ends_at"), 16);
  const ends = endsRaw ? localToIso(endsRaw, country) : null;
  if (endsRaw && !ends) return { error: "L'heure de fin n'est pas valide." };
  const label = str(form.get("label"), 80);
  if (label.length < 2) return { error: "Donnez un nom à la cérémonie (par exemple « Mariage civil »)." };
  const body: Record<string, unknown> = { label, starts_at: starts, ends_at: ends, venue_name: opt(form.get("venue_name"), 120), address: opt(form.get("address"), 200) };
  const pinRaw = str(form.get("pin"), 300);
  if (pinRaw) {
    const pin = parsePin(pinRaw);
    if (!pin) return { error: "Je n'ai pas compris la position. Collez les coordonnées de Google Maps, par exemple 5.3599, -4.0083." };
    Object.assign(body, pin);
  } else Object.assign(body, { lat: null, lng: null });
  return { body };
}

export async function addSessionAction(id: number, country: string, _prev: FormState, form: FormData): Promise<FormState> {
  const r = sessionBody(form, country);
  if (!r.body) return { error: r.error };
  try {
    await org(`/v1/events/${id}/sessions`, { method: "POST", json: r.body });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true, notice: "Cérémonie ajoutée." };
}

export async function updateSessionAction(id: number, sessionId: number, country: string, _prev: FormState, form: FormData): Promise<FormState> {
  const r = sessionBody(form, country);
  if (!r.body) return { error: r.error };
  try {
    await org(`/v1/events/${id}/sessions/${sessionId}`, { method: "PUT", json: r.body });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true, notice: "Cérémonie modifiée." };
}

export async function deleteSessionAction(id: number, sessionId: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/events/${id}/sessions/${sessionId}`, { method: "DELETE" });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true };
}

// ---- guests --------------------------------------------------------------------------------------------------------------------------

export async function addGuestsAction(id: number, _prev: FormState, form: FormData): Promise<FormState> {
  const { guests, errors } = parseGuestLines(str(form.get("lines"), 60_000));
  if (!guests.length) return { error: errors[0] ?? "Écrivez au moins un invité : un par ligne, par exemple « Awa Koné; 07 01 02 03 04; Famille »." };
  try {
    const r = await org<{ created: unknown[]; skipped: { display_name: string }[] }>(`/v1/events/${id}/guests`, { method: "POST", json: { guests } });
    touch(id);
    const parts = [`${r.created.length} invité${r.created.length > 1 ? "s" : ""} ajouté${r.created.length > 1 ? "s" : ""}.`];
    if (r.skipped.length) parts.push(`${r.skipped.length} déjà sur la liste (même numéro) : ${r.skipped.slice(0, 5).map((s) => s.display_name).join(", ")}.`);
    if (errors.length) parts.push(`Lignes ignorées : ${errors.slice(0, 3).join(" ")}`);
    return { ok: true, notice: parts.join(" ") };
  } catch (e) {
    return fail(e);
  }
}

export async function markInvitedAction(id: number, guestId: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/events/${id}/guests/${guestId}/invited`, { method: "POST" });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true };
}

export async function rotateLinkAction(id: number, guestId: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/events/${id}/guests/${guestId}/rotate-link`, { method: "POST" });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true, notice: "Nouveau lien créé : l'ancien ne fonctionne plus." };
}

export async function deleteGuestAction(id: number, guestId: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/events/${id}/guests/${guestId}`, { method: "DELETE" });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true };
}

// ---- committee -----------------------------------------------------------------------------------------------------------------------

export async function addMemberAction(id: number, _prev: FormState, form: FormData): Promise<FormState> {
  const role = str(form.get("role"), 10);
  const name = str(form.get("name"), 80);
  const phone = str(form.get("phone"), 30);
  if (name.length < 2 || !phone) return { error: "Indiquez le nom et le numéro de la personne." };
  if (!["lead", "treasurer", "member"].includes(role)) return { error: "Choisissez son rôle." };
  try {
    const m = await org<{ whatsapp_link: string }>(`/v1/events/${id}/members`, { method: "POST", json: { phone, display_name: name, role } });
    touch(id);
    return { ok: true, notice: `${name} est au comité. Envoyez-lui le message pour qu'elle ou il se connecte avec ce numéro.`, link: m.whatsapp_link };
  } catch (e) {
    return fail(e);
  }
}

export async function removeMemberAction(id: number, memberId: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/events/${id}/members/${memberId}`, { method: "DELETE" });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true };
}

// ---- money ---------------------------------------------------------------------------------------------------------------------------

export async function moderateAction(id: number, contributionId: number, visible: boolean, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/events/${id}/contributions/${contributionId}/message`, { method: "PUT", json: { visible } });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true };
}

/** Re-prove the password, keep the fresh token, then run the money call with it. */
async function withStepUp<T>(form: FormData, run: (token: string) => Promise<T>): Promise<{ result?: T; error?: string }> {
  const s = await stepUp(str(form.get("password"), 200));
  if (!s.ok) return { error: s.error };
  (await cookies()).set(COOKIE_AT, s.token, cookieOptions(Math.max(30, s.expiresIn - 15)));
  try {
    return { result: await run(s.token) };
  } catch (e) {
    return { error: fail(e).error };
  }
}

export async function requestWithdrawalAction(id: number, _prev: FormState, form: FormData): Promise<FormState> {
  const amount = num(form.get("amount"));
  const provider = str(form.get("provider"), 10);
  const wallet = str(form.get("wallet"), 30);
  if (!amount) return { error: "Indiquez le montant à retirer, en FCFA." };
  if (!["wave", "orange", "mtn", "moov"].includes(provider)) return { error: "Choisissez l'opérateur Mobile Money." };
  if (!wallet) return { error: "Indiquez le numéro qui doit recevoir l'argent." };
  const r = await withStepUp(form, (token) => org(`/v1/events/${id}/withdrawals`, { method: "POST", token, json: { amount_xof: amount, provider, wallet_phone: wallet, reason: opt(form.get("reason"), 200) } }));
  if (r.error) return { error: r.error };
  touch(id);
  return { ok: true, notice: "Demande enregistrée." };
}

export async function signWithdrawalAction(id: number, withdrawalId: number, decision: "approve" | "reject", _prev: FormState, form: FormData): Promise<FormState> {
  const r = await withStepUp(form, (token) => org(`/v1/events/${id}/withdrawals/${withdrawalId}/${decision}`, { method: "POST", token }));
  if (r.error) return { error: r.error };
  touch(id);
  return { ok: true, notice: decision === "approve" ? "Votre signature est enregistrée." : "Le retrait est refusé : l'argent reste dans la cagnotte." };
}

export async function cancelWithdrawalAction(id: number, withdrawalId: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/events/${id}/withdrawals/${withdrawalId}/cancel`, { method: "POST" });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true };
}

/** Pick a template from the preview page, without opening the settings. */
export async function chooseTemplateAction(id: number, template: string, _prev?: FormState, _form?: FormData): Promise<FormState> {
  if (!/^[a-z]{3,16}$/.test(template)) return { error: "Modèle non valide." };
  try {
    await org(`/v1/events/${id}`, { method: "PATCH", json: { card_template: template } });
  } catch (e) {
    return fail(e);
  }
  touch(id);
  return { ok: true, notice: "Modèle enregistré : vos invités le verront dès maintenant." };
}
