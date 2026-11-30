import { CardArt } from "@/components/CardArt";
import { TrackedLink } from "@/components/TrackedLink";
import { dateLong, headlineDate } from "@/lib/format";
import type { PublicEvent } from "@/lib/types";
import { copyFor, kindLabel } from "@/lib/server-values";

const Verified = () => <p className="verified"><span aria-hidden="true">✓</span> Page vérifiée par eventAfrik</p>;

export function Hero({ event, guestName, closed, token }: { event: PublicEvent; guestName?: string; closed?: boolean; token?: string }) {
  const when = headlineDate(event);
  const copy = copyFor(event.tone);
  if (event.tone === "hommage") {
    return (
      <header className="hero">
        <div className="wrap">
          <div className="hero-art">{event.photo_ver > 0 ? <img className="portrait" src={`/api/photo/${event.slug}?v=${event.photo_ver}`} alt="" width={132} height={132} /> : <CardArt template={event.card_template} />}</div>
          <p className="hero-lead">{guestName ? `${guestName}, la famille vous informe du décès de` : "La famille vous informe du décès de"}</p>
          <h1 className="hero-names">{event.host_names}</h1>
          {event.death_date && <p className="hero-meta">Décédé(e) le {dateLong(event.death_date)}</p>}
          {event.city && <p className="hero-meta">{event.city}</p>}
          {event.description && <p className="hero-note">{event.description}</p>}
          {event.verified && <Verified />}
          {!closed && (
            <p className="hero-actions">
              <a className="btn" href="#programme">Voir le programme</a>
              {event.cagnotte.enabled && <TrackedLink className="btn btn-quiet" href="#don" token={token} track="gift">{copy.giveCta}</TrackedLink>}
            </p>
          )}
        </div>
      </header>
    );
  }
  return (
    <header className="hero">
      <div className="band" aria-hidden="true" />
      <div className="wrap">
        {event.photo_ver > 0 && <img className="portrait" src={`/api/photo/${event.slug}?v=${event.photo_ver}`} alt="" width={132} height={132} />}
        <p className="hero-lead">{guestName ? `${guestName}, vous êtes invité(e)` : `${kindLabel(event.kind)} · ${event.title}`}</p>
        <h1 className="hero-names">{event.host_names}</h1>
        {guestName && <p className="hero-meta">{event.title}</p>}
        {when && <p className="hero-meta hero-when">{when}</p>}
        {event.city && <p className="hero-meta">{event.city}</p>}
        {event.description && <p className="hero-note">{event.description}</p>}
        {event.verified && <Verified />}
        {!closed && (
          <p className="hero-actions">
            {guestName && <TrackedLink className="btn btn-saffron" href="#repondre" token={token} track="rsvp">{copy.openCta}</TrackedLink>}
            {event.cagnotte.enabled && <TrackedLink className="btn btn-quiet" href="#don" token={token} track="gift">Voir la cagnotte</TrackedLink>}
          </p>
        )}
      </div>
      <div className="band" aria-hidden="true" />
    </header>
  );
}
