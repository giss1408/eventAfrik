import type { Metadata } from "next";
import { closeEventAction, publishAction } from "@/app/app/actions";
import { declareFeeAction, startFeeAction } from "@/app/app/direct-actions";
import { FeePanel } from "@/components/direct/FeePanel";
import { ActionForm } from "@/components/org/ActionForm";
import { CopyButton } from "@/components/org/CopyButton";
import { VideoButton } from "@/components/org/VideoButton";
import { Tile } from "@/components/org/ui";
import { fcfa } from "@/lib/format";
import { CAN, getEvent, orgPage, parseId } from "@/lib/org";
import type { FeeState } from "@/lib/direct";
import type { Stats } from "@/lib/org-types";
import Link from "next/link";

export const metadata: Metadata = { title: "Aperçu" };

export default async function Overview({ params }: { params: Promise<{ id: string }> }) {
  const id = parseId((await params).id);
  const e = await getEvent(id);
  const s = await orgPage<Stats>(`/v1/events/${id}/stats`);
  const base = `/app/evenements/${id}`;
  const fee = e.status === "draft" && CAN.money(e.my_role) ? await orgPage<FeeState>(`/v1/fees/events/${id}`) : null;
  const hommage = e.tone === "hommage";
  const answered = s.guests - s.rsvp.pending.guests;
  const pct = (n: number) => (s.guests ? Math.round((n / s.guests) * 100) : 0);
  const clicks = s.clicks;
  const clickTotal = clicks.rsvp + clicks.gift + clicks.map + clicks.calendar;
  const checklist = [
    { done: !!e.sessions?.length || !!e.starts_on, text: "Ajouter la date ou les cérémonies", href: `${base}/programme` },
    { done: s.guests > 0, text: "Ajouter vos invités", href: `${base}/invites` },
    { done: s.invited > 0, text: "Envoyer les invitations sur WhatsApp", href: `${base}/invites` },
  ];

  return (
    <>
      {e.status === "draft" && (
        <section className="panel">
          <h2>Avant de publier</h2>
          <ul className="checklist">
            {checklist.map((c) => (
              <li key={c.text} className={c.done ? "done" : ""}>
                <span className="tick" aria-hidden="true">{c.done ? "✓" : ""}</span>
                {c.done ? c.text : <Link href={c.href}>{c.text}</Link>}
              </li>
            ))}
          </ul>
          <p className="hint">La page n&apos;est visible de personne tant que vous ne l&apos;avez pas publiée. Seule la date (ou une cérémonie) est indispensable.</p>
          <div className="actions"><a className="btn btn-quiet btn-sm" href={`${base}/apercu`}>Voir un aperçu animé</a></div>
          {CAN.edit(e.my_role) && <ActionForm action={publishAction.bind(null, id)} submit="Publier la page" />}
        </section>
      )}
      {fee?.due && <FeePanel title="Frais de publication" state={fee} start={startFeeAction.bind(null, { event: id })} declare={(ref) => declareFeeAction.bind(null, ref)} />}
      {e.status === "published" && (
        <section className="panel">
          <h2>La page est en ligne</h2>
          <p className="muted">Partagez ce lien, ou envoyez à chaque invité son lien personnel depuis l&apos;onglet Invités.</p>
          <p className="linkbox"><code>{e.public_url}</code></p>
          <div className="actions">
            <CopyButton text={e.public_url} />
            <a className="btn btn-quiet btn-sm" href={e.public_url} target="_blank" rel="noopener noreferrer">Voir la page</a>
            <a className="btn btn-quiet btn-sm" href={`${base}/apercu`}>Aperçu de l&apos;animation</a>
            <a className="btn btn-quiet btn-sm" href={`${base}/statut.png`} download>Image pour mon statut</a>
            <VideoButton eventId={id} slug={e.slug} />
          </div>
          <p className="hint">Un statut WhatsApp ne peut pas contenir de lien : publiez l&apos;image et collez le lien de la page dans la légende.</p>
        </section>
      )}
      {e.status === "published" && (e.verified ? (
        <p className="msg msg-ok" role="status">✓ Page vérifiée par l&apos;équipe eventAfrik : vos invités voient le badge « Page vérifiée ».</p>
      ) : hommage ? (
        <p className="msg msg-info">Pour afficher le badge « Page vérifiée » (il rassure les donateurs), le chef de famille et le trésorier doivent être au comité et s&apos;être connectés avec leur propre numéro. L&apos;équipe eventAfrik vérifie ensuite la page.</p>
      ) : null)}
      {e.status === "closed" && <p className="msg msg-info">L&apos;événement est clos : plus de réponses ni de contributions. La page reste consultable.</p>}

      <section>
        <h2 className="sr-only">Chiffres</h2>
        <div className="tiles">
          <Tile label="Invités" value={s.guests} hint={s.guests ? `${s.invited} invitation${s.invited > 1 ? "s" : ""} envoyée${s.invited > 1 ? "s" : ""}, ${s.opened} ouverte${s.opened > 1 ? "s" : ""}` : "Aucun pour l'instant"} />
          <Tile label={hommage ? "Personnes présentes" : "Personnes attendues"} value={s.expected_people} hint={`${s.rsvp.yes.guests} réponse${s.rsvp.yes.guests > 1 ? "s" : ""} « oui »`} />
          {(s.invited > 0 || clickTotal > 0) && <Tile label="Clics sur l'invitation" value={clickTotal} hint={`Itinéraire ${clicks.map} · Réponse ${clicks.rsvp} · ${hommage ? "Dons" : "Cagnotte"} ${clicks.gift} · Calendrier ${clicks.calendar}`} />}
          <Tile label="Réponses reçues" value={`${answered} sur ${s.guests}`} hint={s.rsvp.pending.guests ? `${s.rsvp.pending.guests} en attente` : s.guests ? "Tout le monde a répondu" : undefined} />
          {s.cagnotte && e.cagnotte_enabled && <Tile label={hommage ? "Dons reçus" : "Cagnotte"} value={fcfa(s.cagnotte.gross_xof)} hint={`${s.cagnotte.contributions} contribution${s.cagnotte.contributions > 1 ? "s" : ""} · disponible ${fcfa(s.cagnotte.available_xof)}`} />}
        </div>
        {s.guests > 0 && (
          <div className="bar" role="img" aria-label={`Oui ${pct(s.rsvp.yes.guests)} %, peut-être ${pct(s.rsvp.maybe.guests)} %, non ${pct(s.rsvp.no.guests)} %, sans réponse ${pct(s.rsvp.pending.guests)} %`}>
            <span className="bar-yes" style={{ width: `${pct(s.rsvp.yes.guests)}%` }} />
            <span className="bar-maybe" style={{ width: `${pct(s.rsvp.maybe.guests)}%` }} />
            <span className="bar-no" style={{ width: `${pct(s.rsvp.no.guests)}%` }} />
          </div>
        )}
      </section>

      {(e.status === "published") && CAN.owner(e.my_role) && (
        <details className="danger-zone">
          <summary>Clore l&apos;événement</summary>
          <p className="muted">Les invités ne pourront plus répondre ni contribuer. La page reste en ligne pour être consultée. Cette action ne peut pas être annulée.</p>
          <ActionForm action={closeEventAction.bind(null, id)} submit="Oui, clore l'événement" variant="danger" />
        </details>
      )}
    </>
  );
}
