"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { isDate, monthRange, today } from "@/lib/calendar";
import type { FormState } from "@/lib/form-state";
import { OrgError, org } from "@/lib/org";

const str = (v: FormDataEntryValue | null, max: number) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, max) : "");
const CATEGORIES = ["traiteur", "fleuriste", "salle", "photo", "dj", "decor", "transport", "tenue", "autre"];

function fail(e: unknown): FormState {
  if (e instanceof OrgError) return { error: e.userMessage ?? "L'opération n'a pas pu aboutir. Vérifiez les informations et réessayez." };
  throw e;
}

function profileBody(form: FormData) {
  return {
    business_name: str(form.get("business_name"), 120),
    category: str(form.get("category"), 16),
    city: str(form.get("city"), 80),
    description: str(form.get("description"), 2000) || null,
    contact_phone: str(form.get("contact_phone"), 30),
  };
}

function check(b: ReturnType<typeof profileBody>): string | null {
  if (b.business_name.length < 2) return "Indiquez le nom de votre entreprise.";
  if (!CATEGORIES.includes(b.category)) return "Choisissez votre métier.";
  if (b.city.length < 2) return "Indiquez votre ville.";
  if (!b.contact_phone) return "Indiquez le numéro WhatsApp où les organisateurs peuvent vous joindre.";
  return null;
}

export async function createVendorAction(_prev: FormState, form: FormData): Promise<FormState> {
  const body = profileBody(form);
  const bad = check(body);
  if (bad) return { error: bad };
  try {
    await org("/v1/vendor/me", { method: "POST", json: { ...body, country: str(form.get("country"), 2) || "CI" } });
  } catch (e) {
    return fail(e);
  }
  revalidatePath("/app", "layout");
  redirect("/app/prestataire?cree=1");
}

export async function updateVendorAction(_prev: FormState, form: FormData): Promise<FormState> {
  const body = profileBody(form);
  const bad = check(body);
  if (bad) return { error: bad };
  try {
    await org("/v1/vendor/me", { method: "PATCH", json: body });
  } catch (e) {
    return fail(e);
  }
  revalidatePath("/app/prestataire", "layout");
  return { ok: true, notice: "Votre profil est à jour." };
}

/**
 * The month's days that were ticked are the days she is NOT available. The server compares them with what is saved and sends only the
 * difference, for days that are not past: a forged form can neither touch other months nor rewrite history.
 */
export async function saveCalendarAction(month: string, _prev: FormState, form: FormData): Promise<FormState> {
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) return { error: "Mois non valide." };
  const [y, m] = month.split("-").map(Number) as [number, number];
  const { from, to } = monthRange(y, m);
  const floor = today();
  const inScope = (d: string) => isDate(d) && d >= from && d <= to && d >= floor;
  let saved: string[];
  try {
    saved = (await org<{ blocked: string[] }>(`/v1/vendor/me/blocked-dates?from=${from}&to=${to}`)).blocked;
  } catch (e) {
    return fail(e);
  }
  const ticked = new Set(form.getAll("day").map(String).filter(inScope));
  const have = new Set(saved.filter(inScope));
  const add = [...ticked].filter((d) => !have.has(d));
  const remove = [...have].filter((d) => !ticked.has(d));
  if (!add.length && !remove.length) return { ok: true, notice: "Aucun changement." };
  try {
    await org("/v1/vendor/me/blocked-dates", { method: "PUT", json: { add, remove } });
  } catch (e) {
    return fail(e);
  }
  revalidatePath("/app/prestataire", "layout");
  const parts = [];
  if (add.length) parts.push(`${add.length} jour${add.length > 1 ? "s" : ""} bloqué${add.length > 1 ? "s" : ""}`);
  if (remove.length) parts.push(`${remove.length} jour${remove.length > 1 ? "s" : ""} libéré${remove.length > 1 ? "s" : ""}`);
  return { ok: true, notice: `Calendrier enregistré : ${parts.join(", ")}.` };
}
