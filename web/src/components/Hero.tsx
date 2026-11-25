import { COPY, KIND_LABEL, dateLong, headlineDate } from "@/lib/format";
import type { PublicEvent } from "@/lib/types";

export function Hero({ event, guestName, closed }: { event: PublicEvent; guestName?: string; closed?: boolean }) {
  const when = headlineDate(event);
  const copy = COPY[event.tone];
  if (event.tone === "hommage") {
    return (
      <header className="hero">
        <div className="wrap">
          <p className="hero-lead">{guestName ? `${guestName}, la famille vous informe du décès de` : "La famille vous informe du décès de"}</p>
          <h1 className="hero-names">{event.host_names}</h1>
          {event.death_date && <p className="hero-meta">Décédé(e) le {dateLong(event.death_date)}</p>}
          {event.city && <p className="hero-meta">{event.city}</p>}
          {event.description && <p className="hero-note">{event.description}</p>}
          {!closed && (
            <p className="hero-actions">
              <a className="btn" href="#programme">Voir le programme</a>
              {event.cagnotte.enabled && <a className="btn btn-quiet" href="#don">{copy.giveCta}</a>}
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
        <p className="hero-lead">{guestName ? `${guestName}, vous êtes invité(e)` : `${KIND_LABEL[event.kind]} · ${event.title}`}</p>
        <h1 className="hero-names">{event.host_names}</h1>
        {guestName && <p className="hero-meta">{event.title}</p>}
        {when && <p className="hero-meta hero-when">{when}</p>}
        {event.city && <p className="hero-meta">{event.city}</p>}
        {event.description && <p className="hero-note">{event.description}</p>}
        {!closed && guestName && (
          <p className="hero-actions">
            <a className="btn btn-saffron" href="#repondre">{copy.openCta}</a>
          </p>
        )}
      </div>
      <div className="band" aria-hidden="true" />
    </header>
  );
}
