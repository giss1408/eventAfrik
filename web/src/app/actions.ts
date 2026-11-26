"use server";

import { redirect } from "next/navigation";
import { ApiError, postClick, postContribution, postOpen, postRsvp, postSandboxSettle } from "@/lib/api";

export interface FormState {
  ok?: boolean;
  error?: string;
  fields?: Record<string, string>;
}

const TOKEN = /^[A-Za-z0-9_-]{16,64}$/;
const REF = /^[A-Z2-9]{8,20}$/;
const SLUG = /^[A-Za-z0-9_-]{4,24}$/;
const text = (v: FormDataEntryValue | null, max: number) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim().slice(0, max) : "");

function fail(e: unknown): FormState {
  if (e instanceof ApiError) return { error: e.userMessage ?? "Nous n'avons pas pu enregistrer votre demande. Vérifiez les informations et réessayez." };
  throw e;
}

/** Called once from the browser when the invitation is really displayed (link previews and crawlers never run it). */
export async function openAction(token: string): Promise<void> {
  if (!TOKEN.test(token)) return;
  try {
    await postOpen(token);
  } catch {
    /* counting an opening must never disturb the guest */
  }
}

/** Which button a guest tapped. Best effort: it must never get in the way of the tap itself. */
export async function trackClickAction(token: string, target: string): Promise<void> {
  if (!TOKEN.test(token) || !["rsvp", "gift", "map", "calendar"].includes(target)) return;
  try {
    await postClick(token, target);
  } catch {}
}

export async function rsvpAction(token: string, _prev: FormState, form: FormData): Promise<FormState> {
  if (!TOKEN.test(token)) return { error: "Ce lien n'est pas valide." };
  const answer = text(form.get("answer"), 8);
  if (!["yes", "no", "maybe"].includes(answer)) return { error: "Choisissez une réponse." };
  const partyRaw = text(form.get("party"), 3);
  const party = answer === "yes" && /^\d{1,2}$/.test(partyRaw) ? Number(partyRaw) : undefined;
  const sessionIds = form.getAll("session").map((v) => String(v)).filter((v) => /^\d{1,9}$/.test(v)).map(Number).slice(0, 20);
  const note = text(form.get("note"), 300);
  try {
    await postRsvp(token, { answer, ...(party !== undefined ? { party } : {}), ...(sessionIds.length ? { session_ids: sessionIds } : {}), ...(note ? { note } : {}) });
    return { ok: true };
  } catch (e) {
    return { ...fail(e), fields: { answer } };
  }
}

export async function contributeAction(slug: string, _prev: FormState, form: FormData): Promise<FormState> {
  if (!SLUG.test(slug)) return { error: "Ce lien n'est pas valide." };
  const amount = Number(text(form.get("amount"), 12).replace(/[\s  ]/g, ""));
  if (!Number.isInteger(amount) || amount <= 0) return { error: "Indiquez le montant en FCFA." };
  const key = text(form.get("key"), 64);
  if (key.length < 8) return { error: "Rechargez la page et réessayez." };
  const anonymous = form.get("anonymous") === "on";
  const name = text(form.get("name"), 80);
  const phone = text(form.get("phone"), 20);
  const message = text(form.get("message"), 500);
  let ref: string;
  let payUrl: string | null | undefined;
  let direct: boolean | undefined;
  const operator = text(form.get("operator"), 8);
  try {
    const c = await postContribution(slug, {
      amount_xof: amount, anonymous, show_amount: !anonymous && form.get("show_amount") === "on",
      ...(!anonymous && name ? { donor_name: name } : {}), ...(phone ? { donor_phone: phone } : {}), ...(["wave", "orange", "mtn", "moov"].includes(operator) ? { operator } : {}), ...(message ? { message } : {}),
    }, key);
    ref = c.ref;
    payUrl = c.pay_url;
    direct = c.direct;
  } catch (e) {
    return { ...fail(e), fields: { amount: String(amount) } };
  }
  if (direct) redirect(`/p/${ref}`); // the family's number, the amount and the reference
  // the aggregator's checkout when there is one, otherwise the receipt page that waits for the operator's confirmation
  redirect(payUrl && /^https:\/\//.test(payUrl) ? payUrl : `/r/${ref}`);
}

/** Test aid, only wired when SANDBOX_UI=1 (and the API refuses it in production anyway). */
export async function sandboxSettleAction(ref: string): Promise<void> {
  if (process.env.SANDBOX_UI !== "1" || !REF.test(ref)) return;
  try {
    await postSandboxSettle(ref);
  } catch {}
  redirect(`/r/${ref}`);
}
