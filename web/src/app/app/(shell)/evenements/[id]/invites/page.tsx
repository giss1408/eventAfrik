import type { Metadata } from "next";
import Link from "next/link";
import { addGuestsAction, deleteGuestAction, markInvitedAction, rotateLinkAction } from "@/app/app/actions";
import { ActionForm } from "@/components/org/ActionForm";
import { CopyButton } from "@/components/org/CopyButton";
import { Chip, Empty } from "@/components/org/ui";
import { RSVP } from "@/lib/labels";
import { CAN, getEvent, orgPage, parseId } from "@/lib/org";
import type { GuestRow, Stats } from "@/lib/org-types";
import { notFound } from "next/navigation";
import { statusOf } from "@/lib/server-values";

export const metadata: Metadata = { title: "Invités" };
const FILTERS: [string, string][] = [["", "Tous"], ["pending", "En attente"], ["yes", "Viennent"], ["maybe", "Peut-être"], ["no", "Ne viennent pas"]];

export default async function Guests({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ rsvp?: string }> }) {
  const id = parseId((await params).id);
  const e = await getEvent(id);
  if (!CAN.guests(e.my_role)) notFound();
  const rsvp = (await searchParams).rsvp;
  const filter = rsvp && ["pending", "yes", "maybe", "no"].includes(rsvp) ? rsvp : "";
  const [list, s] = await Promise.all([
    orgPage<{ total: number; items: GuestRow[] }>(`/v1/events/${id}/guests?links=true&limit=200${filter ? `&rsvp=${filter}` : ""}`),
    orgPage<Stats>(`/v1/events/${id}/stats`),
  ]);
  const base = `/app/evenements/${id}/invites`;
  const hommage = e.tone === "hommage";
  const count = (k: string) => (k === "" ? s.guests : s.rsvp[k as "yes"].guests);
  const live = e.status === "published";
  return (
    <>
      {!live && s.guests > 0 && <p className="msg msg-info">Les invitations s&apos;ouvriront quand la page sera publiée (onglet Aperçu).</p>}
      <section className="panel">
        <div className="sectionhead">
          <h2>Ajouter des invités</h2>
        </div>
        <ActionForm action={addGuestsAction.bind(null, id)} submit="Ajouter à la liste" reset>
          <div className="field">
            <label htmlFor="lines">Un invité par ligne</label>
            <textarea id="lines" name="lines" rows={5} placeholder={"Awa Koné; 07 01 02 03 04; Famille; 2\nYao Traoré; 05 05 05 05 05; Collègues\nTante Mariam"} />
            <p className="hint">Nom, puis (facultatif) numéro WhatsApp, groupe et nombre de places, séparés par un point-virgule. Vous pouvez coller une liste depuis Excel. Sans numéro, vous partagerez le lien vous-même.</p>
          </div>
        </ActionForm>
      </section>

      <section className="panel">
        <div className="sectionhead">
          <h2>{list.total} invité{list.total > 1 ? "s" : ""}{filter ? ` · ${FILTERS.find((f) => f[0] === filter)?.[1].toLowerCase()}` : ""}</h2>
          {s.guests > 0 && <a className="btn btn-quiet btn-sm" href={`${base}.csv`}>Exporter pour Excel</a>}
        </div>
        {s.guests > 0 && (
          <nav className="filters" aria-label="Filtrer par réponse">
            {FILTERS.map(([k, label]) => (
              <Link key={k} href={k ? `${base}?rsvp=${k}` : base} className={filter === k ? "filter filter-on" : "filter"} aria-current={filter === k ? "true" : undefined}>
                {label} <span>{count(k)}</span>
              </Link>
            ))}
          </nav>
        )}
        {!list.items.length ? (
          <Empty title={filter ? "Personne dans cette catégorie" : "Votre liste est vide"}>
            {!filter && <p>Collez vos premiers invités ci-dessus. Chacun reçoit un lien personnel et peut répondre sans application ni compte.</p>}
          </Empty>
        ) : (
          <table className="table">
            <thead>
              <tr><th>Invité</th><th>Places</th><th>Réponse</th><th>Invitation</th><th><span className="sr-only">Actions</span></th></tr>
            </thead>
            <tbody>
              {list.items.map((g) => {
                const [rl, rc] = statusOf(RSVP, g.rsvp);
                return (
                  <tr key={g.id}>
                    <td data-label="Invité">
                      <div>
                        <strong>{g.display_name}</strong>
                        <span className="muted block">{[g.group_label, g.phone].filter(Boolean).join(" · ") || "Sans numéro"}</span>
                      </div>
                    </td>
                    <td data-label="Places">{g.party_size}</td>
                    <td data-label="Réponse">
                      <Chip label={rl} cls={rc} />
                      {(g.rsvp === "yes" && g.rsvp_party) || g.rsvp_note ? (
                        <div>
                          {g.rsvp === "yes" && g.rsvp_party ? <span className="muted block">{g.rsvp_party} personne{g.rsvp_party > 1 ? "s" : ""}</span> : null}
                          {g.rsvp_note && <span className="muted block note">« {g.rsvp_note} »</span>}
                        </div>
                      ) : null}
                    </td>
                    <td data-label="Invitation">
                      {g.first_opened_at ? <Chip label="Ouverte" cls="chip-ok" /> : g.invited_at ? <Chip label="Envoyée" cls="chip-draft" /> : <Chip label="À envoyer" cls="chip-muted" />}
                    </td>
                    <td data-label="Actions" className="cell-actions"><div className="rowactions">
                      {g.whatsapp_link ? (
                        <a className="btn btn-wa btn-sm" href={g.whatsapp_link} target="_blank" rel="noopener noreferrer">WhatsApp</a>
                      ) : null}
                      {g.link && <CopyButton text={g.link} label={g.whatsapp_link ? "Copier" : "Copier le lien"} />}
                      <details className="more more-inline">
                        <summary>Autres</summary>
                        {!g.invited_at && <ActionForm bare action={markInvitedAction.bind(null, id, g.id)} submit="Marquer comme envoyée" variant="quiet" />}
                        <ActionForm bare action={rotateLinkAction.bind(null, id, g.id)} submit="Nouveau lien" variant="quiet" />
                        <ActionForm bare action={deleteGuestAction.bind(null, id, g.id)} submit="Retirer de la liste" variant="danger" />
                      </details>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
        {list.total > list.items.length && <p className="hint">Les {list.items.length} premiers sont affichés. Exportez pour Excel pour voir toute la liste.</p>}
        {hommage && s.guests > 0 && <p className="hint">Le message envoyé aux invités annonce le décès avec le programme des cérémonies.</p>}
      </section>
    </>
  );
}
