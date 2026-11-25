import type { Metadata } from "next";
import { changePasswordAction } from "@/app/auth-actions";
import { ActionForm } from "@/components/org/ActionForm";
import { requireSession } from "@/lib/org";

export const metadata: Metadata = { title: "Changer mon mot de passe" };

export default async function ChangePassword() {
  const c = await requireSession(true);
  return (
    <>
      <div className="pagehead"><h1>Changer mon mot de passe</h1></div>
      <div className="panel narrow">
        {c.mcp && <p className="msg msg-info">Vous vous êtes connecté avec un mot de passe provisoire. Choisissez le vôtre pour continuer.</p>}
        <ActionForm action={changePasswordAction} submit="Changer mon mot de passe">
          <div className="field">
            <label htmlFor="current">Mot de passe actuel{c.mcp ? " (le provisoire)" : ""}</label>
            <input id="current" name="current" type="password" autoComplete="current-password" required />
          </div>
          <div className="field">
            <label htmlFor="next">Nouveau mot de passe</label>
            <input id="next" name="next" type="password" autoComplete="new-password" required minLength={8} />
            <p className="hint">8 caractères au moins, difficile à deviner.</p>
          </div>
          <div className="field">
            <label htmlFor="again">Nouveau mot de passe, encore une fois</label>
            <input id="again" name="again" type="password" autoComplete="new-password" required minLength={8} />
          </div>
        </ActionForm>
      </div>
    </>
  );
}
