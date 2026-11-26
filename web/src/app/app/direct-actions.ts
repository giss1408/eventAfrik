"use server";

import { revalidatePath } from "next/cache";
import type { FormState } from "@/lib/form-state";
import { OrgError, org, stepUp } from "@/lib/org";

const ID = /^\d{1,9}$/;
const REF = /^[A-Z2-9]{8,20}$/;
const TXN = /^[A-Za-z0-9 ._/-]{0,40}$/;
const OPERATORS = ["wave", "orange", "mtn", "moov"];
const str = (v: FormDataEntryValue | null, max: number) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, max) : "");

/** Whose money: an event's cagnotte, or the signed-in vendor's invoices. */
export type Scope = { event: number } | { vendor: true };
const base = (s: Scope) => ("event" in s ? (ID.test(String(s.event)) ? `/v1/events/${s.event}` : null) : "/v1/vendor");
const refresh = () => revalidatePath("/app", "layout");

async function run(path: string, init: { method?: string; json?: unknown; token?: string }, notice: string): Promise<FormState> {
  try {
    await org(path, { method: "POST", ...init });
  } catch (e) {
    if (e instanceof OrgError) return { error: e.userMessage ?? "L'opération n'a pas pu aboutir. Vérifiez les informations et réessayez." };
    throw e;
  }
  refresh();
  return { ok: true, notice };
}

/** Money steps re-prove the password inside the same action. */
async function withPassword(form: FormData, path: string, init: { method?: string; json?: unknown }, notice: string): Promise<FormState> {
  const s = await stepUp(String(form.get("password") ?? ""));
  if (!s.ok) return { error: s.error };
  return run(path, { ...init, token: s.token }, notice);
}

export async function addWalletAction(scope: Scope, _prev: FormState, form: FormData): Promise<FormState> {
  const root = base(scope);
  const json = { operator: str(form.get("operator"), 8), number: str(form.get("number"), 30), holder_name: str(form.get("holder"), 80) };
  if (!root || !OPERATORS.includes(json.operator)) return { error: "Choisissez l'opérateur." };
  if (!json.number || json.holder_name.length < 2) return { error: "Indiquez le numéro et le nom affiché par l'opérateur." };
  return withPassword(form, `${root}/wallets`, { json }, "Numéro enregistré.");
}

export async function removeWalletAction(scope: Scope, walletId: number, _prev: FormState, form: FormData): Promise<FormState> {
  const root = base(scope);
  if (!root || !ID.test(String(walletId))) return { error: "Demande non valide." };
  return withPassword(form, `${root}/wallets/${walletId}`, { method: "DELETE" }, "Numéro retiré.");
}

export async function approveWalletAction(eventId: number, walletId: number, _prev: FormState, form: FormData): Promise<FormState> {
  if (!ID.test(String(eventId)) || !ID.test(String(walletId))) return { error: "Demande non valide." };
  return withPassword(form, `/v1/events/${eventId}/wallets/${walletId}/approve`, {}, "Le numéro est validé.");
}

export async function decideTransferAction(scope: Scope, ref: string, what: "confirm" | "not-received", _prev: FormState, _form: FormData): Promise<FormState> {
  const root = base(scope);
  if (!root || !REF.test(ref) || !["confirm", "not-received"].includes(what)) return { error: "Demande non valide." };
  return run(`${root}/transfers/${ref}/${what}`, {}, what === "confirm" ? "Paiement confirmé. Pensez à remercier." : "Noté : la personne est invitée à vérifier et à le signaler à nouveau.");
}

export async function startFeeAction(scope: Scope, _prev: FormState, form: FormData): Promise<FormState> {
  if (!base(scope)) return { error: "Demande non valide." };
  const operator = str(form.get("operator"), 8);
  const path = "event" in scope ? `/v1/fees/events/${scope.event}` : "/v1/fees/vendor";
  return run(path, { json: OPERATORS.includes(operator) ? { operator } : {} }, "Suivez les étapes ci-dessous.");
}

export async function declareFeeAction(ref: string, _prev: FormState, form: FormData): Promise<FormState> {
  const txn = str(form.get("txn"), 40);
  if (!REF.test(ref) || !TXN.test(txn)) return { error: "Demande non valide." };
  return run(`/v1/fees/${ref}/declare`, { json: { txn_id: txn || null } }, "Merci. Nous vérifions notre compte.");
}
