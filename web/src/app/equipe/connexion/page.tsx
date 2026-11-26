import type { Metadata } from "next";
import { teamLoginAction } from "@/app/equipe/actions";
import { ActionForm } from "@/components/org/ActionForm";

export const metadata: Metadata = { title: "Connexion" };

export default async function TeamLogin({ searchParams }: { searchParams: Promise<{ refus?: string }> }) {
  const { refus } = await searchParams;
  return (
    <main className="auth">
      <div className="auth-brand"><span className="wordmark">eventAfrik</span><span className="band-mini" aria-hidden="true" /></div>
      <div className="auth-card">
        <h1>Équipe eventAfrik</h1>
        <p className="lead">Réservé à l&apos;équipe.</p>
        {refus && <p className="msg msg-error" role="alert">Votre session a pris fin ou ce compte n&apos;a pas les droits. Reconnectez-vous.</p>}
        <ActionForm action={teamLoginAction} submit="Se connecter">
          <div className="field">
            <label htmlFor="identifier">Numéro ou e-mail</label>
            <input id="identifier" name="identifier" autoComplete="username" required />
          </div>
          <div className="field">
            <label htmlFor="password">Mot de passe</label>
            <input id="password" name="password" type="password" autoComplete="current-password" required />
          </div>
          <div className="field">
            <label htmlFor="code">Code de l&apos;application d&apos;authentification</label>
            <input id="code" name="code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required />
          </div>
        </ActionForm>
      </div>
    </main>
  );
}
