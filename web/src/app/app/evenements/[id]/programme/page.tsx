import type { Metadata } from "next";
import { addSessionAction, deleteSessionAction, updateSessionAction } from "@/app/app/actions";
import { ActionForm } from "@/components/org/ActionForm";
import { Empty } from "@/components/org/ui";
import { groupByDay, hour, tzOf } from "@/lib/format";
import { CAN, getEvent, parseId } from "@/lib/org";
import { isoToLocal } from "@/lib/parse";
import type { Session } from "@/lib/types";
import type { OrgEvent } from "@/lib/org-types";

export const metadata: Metadata = { title: "Programme" };

function Fields({ s, country }: { s?: Session; country: string }) {
  const k = s ? `s${s.id}` : "new";
  return (
    <>
      <div className="field">
        <label htmlFor={`${k}-label`}>Nom de la cérémonie</label>
        <input id={`${k}-label`} name="label" required minLength={2} maxLength={80} defaultValue={s?.label} placeholder="Mariage civil, Veillée, Réception…" />
      </div>
      <div className="row">
        <div className="field">
          <label htmlFor={`${k}-start`}>Début</label>
          <input id={`${k}-start`} type="datetime-local" name="starts_at" required defaultValue={s ? isoToLocal(s.starts_at, country) : ""} />
        </div>
        <div className="field">
          <label htmlFor={`${k}-end`}>Fin (facultatif)</label>
          <input id={`${k}-end`} type="datetime-local" name="ends_at" defaultValue={s?.ends_at ? isoToLocal(s.ends_at, country) : ""} />
        </div>
      </div>
      <p className="hint">Les heures sont celles du pays de l&apos;événement.</p>
      <div className="field">
        <label htmlFor={`${k}-venue`}>Lieu</label>
        <input id={`${k}-venue`} name="venue_name" maxLength={120} defaultValue={s?.venue_name ?? ""} placeholder="Salle Bleue" />
      </div>
      <div className="field">
        <label htmlFor={`${k}-addr`}>Adresse ou quartier</label>
        <input id={`${k}-addr`} name="address" maxLength={200} defaultValue={s?.address ?? ""} placeholder="Riviera Palmeraie, Abidjan" />
      </div>
      <div className="field">
        <label htmlFor={`${k}-pin`}>Position exacte (facultatif)</label>
        <input id={`${k}-pin`} name="pin" maxLength={300} defaultValue={s?.lat != null ? `${s.lat}, ${s.lng}` : ""} placeholder="5.3599, -4.0083" />
        <p className="hint">Les adresses sont rares : ouvrez le lieu dans Google Maps, appuyez longuement sur la carte, copiez les coordonnées et collez-les ici. Vos invités auront un bouton « Voir l&apos;itinéraire ».</p>
      </div>
    </>
  );
}

export default async function Programme({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ nouveau?: string }> }) {
  const id = parseId((await params).id);
  const e: OrgEvent = await getEvent(id);
  const fresh = (await searchParams).nouveau === "1";
  const tz = tzOf(e.country);
  const days = groupByDay(e.sessions ?? [], tz);
  const editable = CAN.edit(e.my_role);
  return (
    <>
      {fresh && <p className="msg msg-ok" role="status">Événement créé. Ajoutez maintenant ses cérémonies, puis vos invités.</p>}
      <section className="panel">
        <h2>Programme</h2>
        {!days.length ? (
          <Empty title="Aucune cérémonie pour l'instant">
            <p>Ajoutez chaque moment de votre événement : mariage coutumier, mairie, église, réception… Vos invités voient le programme jour par jour, avec l&apos;itinéraire.</p>
          </Empty>
        ) : (
          days.map((d) => (
            <div key={d.day} className="day">
              <h3>{d.day}</h3>
              <ul className="sessions">
                {d.items.map((s) => (
                  <li key={s.id}>
                    <div className="session-row">
                      <time className="session-time" dateTime={s.starts_at}>{hour(s.starts_at, tz)}</time>
                      <div>
                        <p className="session-label">{s.label}</p>
                        <p className="muted">{[s.venue_name, s.address].filter(Boolean).join(", ") || "Lieu à préciser"}{s.lat != null ? " · position enregistrée" : ""}</p>
                      </div>
                    </div>
                    {editable && (
                      <details className="more">
                        <summary>Modifier ou supprimer</summary>
                        <ActionForm action={updateSessionAction.bind(null, id, s.id, e.country)} submit="Enregistrer"><Fields s={s} country={e.country} /></ActionForm>
                        <ActionForm action={deleteSessionAction.bind(null, id, s.id)} submit="Supprimer cette cérémonie" variant="danger" />
                      </details>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))
        )}
      </section>
      {editable && (
        <section className="panel">
          <h2>Ajouter une cérémonie</h2>
          <ActionForm action={addSessionAction.bind(null, id, e.country)} submit="Ajouter au programme" reset><Fields country={e.country} /></ActionForm>
        </section>
      )}
    </>
  );
}
