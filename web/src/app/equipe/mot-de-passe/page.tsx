import type { Metadata } from "next";
import { teamPasswordAction } from "@/app/equipe/actions";
import { ActionForm } from "@/components/org/ActionForm";
import { requireTeam } from "@/lib/team";

export const metadata: Metadata = { title: "Changer mon mot de passe" };

export default async function TeamPassword() {
  const c = await requireTeam(true);
  return (
    <main className="auth">
      <div className="auth-brand"><span className="wordmark">eventAfrik</span><span className="band-mini" aria-hidden="true" /></div>
      <div className="auth-card">
        <h1>Mon mot de passe</h1>
        {c.mcp && <p className="msg msg-info">Vous vous êtes connecté avec un mot de passe provisoire. Choisissez le vôtre, puis reconnectez-vous.</p>}
        <ActionForm action={teamPasswordAction} submit="Changer mon mot de passe">
          <div className="field"><label htmlFor="current">Mot de passe actuel</label><input id="current" name="current" type="password" autoComplete="current-password" required /></div>
          <div className="field"><label htmlFor="next">Nouveau mot de passe</label><input id="next" name="next" type="password" autoComplete="new-password" required minLength={8} /></div>
          <div className="field"><label htmlFor="again">Encore une fois</label><input id="again" name="again" type="password" autoComplete="new-password" required minLength={8} /></div>
        </ActionForm>
      </div>
    </main>
  );
}
