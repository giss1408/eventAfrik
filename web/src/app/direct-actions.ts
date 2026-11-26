"use server";

import { revalidatePath } from "next/cache";
import { ApiError, postDeclareTransfer } from "@/lib/api";
import type { FormState } from "@/lib/form-state";

const REF = /^[A-Z2-9]{8,20}$/;
const TXN = /^[A-Za-z0-9 ._/-]{0,40}$/;

/** The payer (no account): "I have sent the money". Nothing is credited until the recipient confirms. */
export async function declareTransferAction(ref: string, _prev: FormState, form: FormData): Promise<FormState> {
  if (!REF.test(ref)) return { error: "Ce lien n'est pas valide." };
  const txn = String(form.get("txn") ?? "").trim();
  if (!TXN.test(txn)) return { error: "Le numéro de transaction ne doit contenir que des lettres, des chiffres, des espaces, points ou tirets." };
  try {
    await postDeclareTransfer(ref, txn || null);
  } catch (e) {
    if (e instanceof ApiError) return { error: e.userMessage ?? "Nous n'avons pas pu enregistrer votre demande. Réessayez dans un instant." };
    throw e;
  }
  revalidatePath(`/p/${ref}`);
  return { ok: true };
}
