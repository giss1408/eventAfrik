import { fcfa, plural } from "@/lib/format";
import type { Contributors, PublicEvent } from "@/lib/types";
import { copyFor } from "@/lib/server-values";

export function Wall({ event, data }: { event: PublicEvent; data: Contributors }) {
  const hommage = event.tone === "hommage";
  const total = event.cagnotte.total_xof;
  const count = event.cagnotte.count ?? 0;
  // nothing to show yet: no empty heading (an empty livre d'or on a funeral page would read as neglect)
  // a hommage page shows only the messages the family approved; a joyful page also shows the donors' names
  if (hommage ? !data.messages.length : !count && !data.messages.length && !data.donors.length) return null;
  return (
    <section className="section" aria-labelledby="h-wall">
      <div className="wrap">
        <h2 id="h-wall">{copyFor(event.tone).wallTitle}</h2>
        {total !== undefined && count > 0 && !hommage && (
          <p className="lead">
            {plural(count, "contribution", "contributions")}, <strong>{fcfa(total)}</strong>{event.cagnotte.goal_xof ? ` sur ${fcfa(event.cagnotte.goal_xof)}` : ""}
          </p>
        )}
        {!hommage && event.cagnotte.goal_xof && total !== undefined && (
          <div className="meter" role="img" aria-label={`${Math.min(100, Math.round((total / event.cagnotte.goal_xof) * 100))} % de l'objectif`}>
            <span style={{ width: `${Math.min(100, (total / event.cagnotte.goal_xof) * 100)}%` }} />
          </div>
        )}
        {data.messages.length > 0 && (
          <ul className="notes">
            {data.messages.map((m, i) => (
              <li key={i}><blockquote>{m.text}</blockquote><p className="muted">{m.from ?? "Anonyme"}</p></li>
            ))}
          </ul>
        )}
        {data.donors.length > 0 && !hommage && (
          <ul className="donors">
            {data.donors.map((d, i) => (
              <li key={i}><span>{d.name}</span>{d.amount_xof ? <span className="muted">{fcfa(d.amount_xof)}</span> : null}</li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
