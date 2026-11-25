import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { ActionForm } from "@/components/org/ActionForm";
import { activateAction } from "@/app/auth-actions";
import { COOKIE_PENDING } from "@/lib/auth-core";

export const metadata: Metadata = { title: "Activer mon compte" };
const mask = (p: string) => p.replace(/\D/g, "").replace(/^(\d{2})\d+(\d{2})$/, "$1 •• •• •• $2");

export default async function Activate() {
  const pending = (await cookies()).get(COOKIE_PENDING)?.value ?? "";
  return (
    <>
      <h1>Activer mon compte</h1>
      <p className="lead">L&apos;équipe eventAfrik vous envoie un code à 6 chiffres sur WhatsApp{pending ? <> au <strong>{mask(pending)}</strong></> : ""}. Saisissez-le ici.</p>
      <ActionForm action={activateAction} submit="Activer">
        {!pending && (
          <div className="field">
            <label htmlFor="phone">Numéro de téléphone</label>
            <input id="phone" name="phone" type="tel" inputMode="tel" autoComplete="tel" required />
          </div>
        )}
        <div className="field">
          <label htmlFor="code">Code reçu</label>
          <input id="code" name="code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required className="code" />
          <p className="hint">Le code reste valable 48 heures. Vous ne le recevez pas ? Patientez un peu : il est envoyé à la main.</p>
        </div>
      </ActionForm>
      <p className="auth-links"><Link href="/connexion">Retour à la connexion</Link></p>
    </>
  );
}
