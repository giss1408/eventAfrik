import { TrackedLink } from "@/components/TrackedLink";
import { groupByDay, hour, tzOf } from "@/lib/format";
import type { PublicEvent } from "@/lib/types";
import { copyFor } from "@/lib/server-values";

export function Programme({ event, token }: { event: PublicEvent; token?: string }) {
  if (!event.sessions.length) return null;
  const tz = tzOf(event.country);
  const days = groupByDay(event.sessions, tz);
  return (
    <section className="section" id="programme" aria-labelledby="h-prog">
      <div className="wrap">
        <h2 id="h-prog">{copyFor(event.tone).programme}</h2>
        {days.map((d) => (
          <div key={d.day} className="day">
            <h3>{d.day}</h3>
            <ul className="prog">
              {d.items.map((s) => (
                <li key={s.id}>
                  <time className="prog-time" dateTime={s.starts_at}>{hour(s.starts_at, tz)}</time>
                  <div>
                    <p className="prog-label">{s.label}</p>
                    {(s.venue_name || s.address) && <p className="prog-where">{[s.venue_name, s.address].filter(Boolean).join(", ")}</p>}
                    {s.maps_url && (
                      <TrackedLink className="link" href={s.maps_url} track="map" token={token} target="_blank" rel="noopener noreferrer">Voir l&apos;itinéraire</TrackedLink>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ))}
        <p>
          <TrackedLink className="link" href={`/api/ics/${event.slug}`} download track="calendar" token={token}>Ajouter au calendrier</TrackedLink>
        </p>
      </div>
    </section>
  );
}
