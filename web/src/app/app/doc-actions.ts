"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import type { FormState } from "@/lib/form-state";
import { readLines } from "@/lib/lines";
import { OrgError, org } from "@/lib/org";
import type { InvoiceRow, QuoteRow } from "@/lib/org-types";

const str = (v: FormDataEntryValue | null, max: number) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, max) : "");
const strs = (f: FormData, k: string) => f.getAll(k).map((v) => (typeof v === "string" ? v : ""));
const opt = (v: FormDataEntryValue | null, max: number) => str(v, max) || null;
const touch = () => revalidatePath("/app/prestataire", "layout");

function fail(e: unknown): FormState {
  if (e instanceof OrgError) return { error: e.userMessage ?? "L'opération n'a pas pu aboutir. Vérifiez les informations et réessayez." };
  throw e;
}

function quoteBody(form: FormData): { body?: Record<string, unknown>; error?: string } {
  const { lines, error } = readLines(strs(form, "line_desc"), strs(form, "line_qty"), strs(form, "line_price"));
  if (error) return { error };
  const client = str(form.get("client_name"), 80);
  const subject = str(form.get("subject"), 160);
  if (client.length < 2) return { error: "Indiquez le nom du client." };
  if (subject.length < 3) return { error: "Donnez un objet au devis, par exemple « Buffet mariage du 11 juillet, 200 personnes »." };
  const deposit = Number(str(form.get("deposit_pct"), 3));
  return {
    body: {
      client_name: client, client_phone: opt(form.get("client_phone"), 30), subject, event_date: opt(form.get("event_date"), 10), valid_until: opt(form.get("valid_until"), 10),
      vat_bps: form.get("vat") === "on" ? 1800 : 0, deposit_bps: Number.isInteger(deposit) && deposit >= 0 && deposit <= 100 ? deposit * 100 : 3000, notes: opt(form.get("notes"), 1000), lines,
    },
  };
}

export async function createQuoteAction(_prev: FormState, form: FormData): Promise<FormState> {
  const r = quoteBody(form);
  if (!r.body) return { error: r.error };
  let q: QuoteRow;
  try {
    q = await org<QuoteRow>("/v1/vendor/quotes", { method: "POST", json: r.body });
  } catch (e) {
    return fail(e);
  }
  touch();
  redirect(`/app/prestataire/devis/${q.id}?cree=1`);
}

export async function updateQuoteAction(id: number, _prev: FormState, form: FormData): Promise<FormState> {
  const r = quoteBody(form);
  if (!r.body) return { error: r.error };
  try {
    await org(`/v1/vendor/quotes/${id}`, { method: "PUT", json: r.body });
  } catch (e) {
    return fail(e);
  }
  touch();
  return { ok: true, notice: "Devis enregistré." };
}

export async function sendQuoteAction(id: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/vendor/quotes/${id}/send`, { method: "POST" });
  } catch (e) {
    return fail(e);
  }
  touch();
  return { ok: true, notice: "Devis prêt à envoyer. Envoyez le message à votre client sur WhatsApp." };
}

export async function withdrawQuoteAction(id: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/vendor/quotes/${id}/withdraw`, { method: "POST" });
  } catch (e) {
    return fail(e);
  }
  touch();
  return { ok: true, notice: "Devis retiré : l'ancien lien ne fonctionne plus. Vous pouvez le modifier puis le renvoyer." };
}

export async function duplicateQuoteAction(id: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  let q: QuoteRow;
  try {
    q = await org<QuoteRow>(`/v1/vendor/quotes/${id}/duplicate`, { method: "POST" });
  } catch (e) {
    return fail(e);
  }
  touch();
  redirect(`/app/prestataire/devis/${q.id}?cree=1`);
}

export async function deleteQuoteAction(id: number, _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org(`/v1/vendor/quotes/${id}`, { method: "DELETE" });
  } catch (e) {
    return fail(e);
  }
  touch();
  redirect("/app/prestataire/devis");
}

export async function fulfillmentAction(id: number, status: "preparing" | "delivered", _prev?: FormState, _form?: FormData): Promise<FormState> {
  try {
    await org<InvoiceRow>(`/v1/vendor/invoices/${id}/fulfillment`, { method: "POST", json: { status } });
  } catch (e) {
    return fail(e);
  }
  touch();
  return { ok: true, notice: status === "preparing" ? "Votre client voit que la commande est en préparation." : "Votre client voit que la commande est livrée." };
}

export async function recordPaymentAction(id: number, _prev: FormState, form: FormData): Promise<FormState> {
  const amount = Number(str(form.get("amount"), 14).replace(/[\s  ]/g, ""));
  if (!Number.isInteger(amount) || amount <= 0) return { error: "Indiquez le montant reçu, en FCFA." };
  const kind = str(form.get("kind"), 8);
  try {
    await org(`/v1/vendor/invoices/${id}/payments`, { method: "POST", json: { amount_xof: amount, kind: ["deposit", "balance", "other"].includes(kind) ? kind : "other", note: opt(form.get("note"), 120) } });
  } catch (e) {
    return fail(e);
  }
  touch();
  return { ok: true, notice: "Paiement enregistré." };
}
