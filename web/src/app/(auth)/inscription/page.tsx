import type { Metadata } from "next";
import Link from "next/link";
import { ActionForm } from "@/components/org/ActionForm";
import { registerAction } from "@/app/auth-actions";

export const metadata: Metadata = { title: "Créer un compte" };

export default function Register() {
  return (
    <>
      <h1>Créer un compte</h1>
      <p className="lead">Pour organiser un mariage, un baptême, un hommage ou un événement d&apos;entreprise.</p>
      <ActionForm action={registerAction} submit="Créer mon compte">
        <div className="field">
          <label htmlFor="name">Votre nom</label>
          <input id="name" name="name" autoComplete="name" required minLength={2} maxLength={80} />
        </div>
        <div className="field">
          <label htmlFor="phone">Numéro de téléphone</label>
          <input id="phone" name="phone" type="tel" inputMode="tel" autoComplete="tel" required placeholder="07 01 02 03 04" />
          <p className="hint">Un code de vérification vous sera envoyé sur WhatsApp par l&apos;équipe eventAfrik.</p>
        </div>
        <div className="field">
          <label htmlFor="password">Mot de passe</label>
          <input id="password" name="password" type="password" autoComplete="new-password" required minLength={8} />
          <p className="hint">8 caractères au moins. Évitez votre numéro et les mots de passe courants.</p>
        </div>
        <label className="check">
          <input type="checkbox" name="consent" required />
          <span>J&apos;accepte que mes données soient utilisées pour gérer mon compte et mes événements.</span>
        </label>
      </ActionForm>
      <p className="auth-links"><Link href="/connexion">J&apos;ai déjà un compte</Link></p>
    </>
  );
}
