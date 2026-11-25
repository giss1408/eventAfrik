import type { Metadata } from "next";
import Link from "next/link";
import { ActionForm } from "@/components/org/ActionForm";
import { resetRequestAction } from "@/app/auth-actions";

export const metadata: Metadata = { title: "Mot de passe oublié" };

export default function Forgot() {
  return (
    <>
      <h1>Mot de passe oublié</h1>
      <p className="lead">Saisissez votre numéro. L&apos;équipe eventAfrik vous envoie un mot de passe provisoire sur WhatsApp ; vous en choisirez un nouveau à la première connexion.</p>
      <ActionForm action={resetRequestAction} submit="Demander un mot de passe">
        <div className="field">
          <label htmlFor="phone">Numéro de téléphone</label>
          <input id="phone" name="phone" type="tel" inputMode="tel" autoComplete="tel" required placeholder="07 01 02 03 04" />
        </div>
      </ActionForm>
      <p className="auth-links"><Link href="/connexion">Retour à la connexion</Link></p>
    </>
  );
}
