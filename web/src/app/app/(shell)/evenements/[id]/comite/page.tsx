import type { Metadata } from "next";
import { addMemberAction, removeMemberAction } from "@/app/app/actions";
import { ActionForm } from "@/components/org/ActionForm";
import { Chip } from "@/components/org/ui";
import { ROLE } from "@/lib/labels";
import { CAN, getEvent, orgPage, parseId } from "@/lib/org";
import type { MemberRow } from "@/lib/org-types";
import { label } from "@/lib/server-values";

export const metadata: Metadata = { title: "Comité" };

export default async function Committee({ params }: { params: Promise<{ id: string }> }) {
  const id = parseId((await params).id);
  const e = await getEvent(id);
  const members = await orgPage<MemberRow[]>(`/v1/events/${id}/members`);
  const hommage = e.tone === "hommage";
  const owner = CAN.owner(e.my_role);
  return (
    <>
      <section className="panel">
        <h2>{hommage ? "Comité d'organisation" : "Comité"}</h2>
        <p className="muted">{hommage ? "Le chef de famille décide ; le trésorier suit les dons. Chaque retrait demande leurs deux signatures." : "Les personnes qui vous aident à organiser. Seul l'organisateur principal gère l'argent."}</p>
        <ul className="people">
          {members.map((m) => (
            <li key={m.id}>
              <div>
                <strong>{m.display_name}</strong>
                <span className="muted block">{m.phone}</span>
              </div>
              <div className="people-end">
                <Chip label={label(ROLE, m.role)} cls="chip-muted" />
                {m.status === "invited" && <Chip label="N'a pas encore ouvert son espace" cls="chip-draft" />}
                {owner && m.role !== "owner" && (
                  <details className="more more-inline">
                    <summary>Retirer</summary>
                    <ActionForm bare action={removeMemberAction.bind(null, id, m.id)} submit="Oui, retirer du comité" variant="danger" />
                  </details>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>
      {owner && (
        <section className="panel">
          <h2>Ajouter quelqu&apos;un</h2>
          <ActionForm action={addMemberAction.bind(null, id)} submit="Ajouter au comité" reset>
            <div className="field">
              <label htmlFor="m-name">Nom</label>
              <input id="m-name" name="name" required minLength={2} maxLength={80} />
            </div>
            <div className="field">
              <label htmlFor="m-phone">Numéro de téléphone</label>
              <input id="m-phone" name="phone" type="tel" inputMode="tel" required placeholder="07 01 02 03 04" />
              <p className="hint">La personne se connecte à eventAfrik avec ce numéro et retrouve l&apos;événement. Sans lien à ouvrir : la place est à elle dès qu&apos;elle se connecte.</p>
            </div>
            <div className="field">
              <label htmlFor="m-role">Rôle</label>
              <select id="m-role" name="role" required defaultValue="">
                <option value="" disabled>Choisir</option>
                <option value="lead">{ROLE.lead}</option>
                <option value="treasurer">{ROLE.treasurer}</option>
                <option value="member">{ROLE.member}</option>
              </select>
              <p className="hint">{hommage ? "Le chef de famille et le trésorier signent les retraits. Un seul de chaque." : "Le chef de famille et le trésorier peuvent voir les contributions. Un seul de chaque."}</p>
            </div>
          </ActionForm>
        </section>
      )}
    </>
  );
}
