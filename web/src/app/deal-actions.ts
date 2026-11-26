"use server";

import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { ApiError, postAcceptDeal, postDeclineDeal, postPayDeal, postSandboxSettleDeal } from "@/lib/api";
import type { FormState } from "@/lib/form-state";

const TOKEN = /^[A-Za-z0-9_-]{16,64}$/;
const REF = /^[A-Z2-9]{8,20}$/;
const text = (v: FormDataEntryValue | null, max: number) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, max) : "");

function fail(e: unknown): FormState {
  if (e instanceof ApiError) return { error: e.userMessage ?? "Nous n'avons pas pu enregistrer votre demande. Réessayez dans un instant." };
  throw e;
}

export async function acceptDealAction(token: string, _prev: FormState, form: FormData): Promise<FormState> {
  if (!TOKEN.test(token)) return { error: "Ce lien n'est pas valide." };
  const name = text(form.get("name"), 80);
  if (name.length < 2) return { error: "Écrivez votre nom pour accepter le devis." };
  try {
    await postAcceptDeal(token, name);
  } catch (e) {
    return fail(e);
  }
  revalidatePath(`/d/${token}`);
  return { ok: true, notice: "Merci, le devis est accepté. Vous pouvez maintenant régler l'acompte." };
}

export async function declineDealAction(token: string, _prev?: FormState, _form?: FormData): Promise<FormState> {
  if (!TOKEN.test(token)) return { error: "Ce lien n'est pas valide." };
  try {
    await postDeclineDeal(token);
  } catch (e) {
    return fail(e);
  }
  revalidatePath(`/d/${token}`);
  return { ok: true, notice: "Le devis est refusé. Le prestataire en est informé." };
}

/** The client chooses WHAT to pay; the amount is the server's. Then the operator's checkout, or the page that waits for the confirmation. */
export async function payDealAction(token: string, kind: "deposit" | "balance", _prev: FormState, form: FormData): Promise<FormState> {
  if (!TOKEN.test(token)) return { error: "Ce lien n'est pas valide." };
  const key = text(form.get("key"), 64);
  if (key.length < 8) return { error: "Rechargez la page et réessayez." };
  let ref: string;
  let payUrl: string | null;
  let direct: boolean | undefined;
  const operator = text(form.get("operator"), 8);
  const phone = text(form.get("payer_phone"), 20);
  try {
    const p = await postPayDeal(token, kind, key, { ...(["wave", "orange", "mtn", "moov"].includes(operator) ? { operator } : {}), ...(phone ? { payer_phone: phone } : {}) });
    direct = p.direct;
    ref = p.ref;
    payUrl = p.pay_url;
  } catch (e) {
    return fail(e);
  }
  if (direct) redirect(`/p/${ref}`);
  redirect(payUrl && /^https:\/\//.test(payUrl) ? payUrl : `/d/${token}?p=${ref}`);
}

export async function sandboxSettleDealAction(token: string, ref: string): Promise<void> {
  if (process.env.SANDBOX_UI !== "1" || !TOKEN.test(token) || !REF.test(ref)) return;
  try {
    await postSandboxSettleDeal(ref);
  } catch {}
  redirect(`/d/${token}?p=${ref}`);
}
