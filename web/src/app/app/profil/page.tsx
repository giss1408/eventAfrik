import type { Metadata } from "next";
import { profileAction } from "@/app/app/actions";
import { ActionForm } from "@/components/org/ActionForm";
import { getMe } from "@/lib/org";

export const metadata: Metadata = { title: "Mon profil" };

export default async function Profile() {
  const me = await getMe();
  return (
    <>
      <div className="pagehead"><h1>Mon profil</h1></div>
      <div className="panel narrow">
        <ActionForm action={profileAction} submit="Enregistrer">
          <div className="field">
            <label htmlFor="name">Votre nom</label>
            <input id="name" name="name" required minLength={2} maxLength={80} defaultValue={me.display_name === "Organisateur" ? "" : me.display_name} autoComplete="name" />
            <p className="hint">Vos invités et les membres du comité voient ce nom.</p>
          </div>
        </ActionForm>
      </div>
    </>
  );
}
