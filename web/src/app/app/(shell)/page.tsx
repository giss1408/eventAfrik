import type { Metadata } from "next";
import Link from "next/link";
import { Chip, Empty } from "@/components/org/ui";
import { dateLong } from "@/lib/format";
import { EVENT_STATUS, KIND, ROLE } from "@/lib/labels";
import { CAN, getMe, orgPage, requireSession } from "@/lib/org";
import type { ToConfirm } from "@/lib/direct";
import type { OrgEvent, Stats } from "@/lib/org-types";
import { label, statusOf } from "@/lib/server-values";

export const metadata: Metadata = { title: "Mes événements" };

export default async function Home() {
  const c = await requireSession();
  const [me, events] = await Promise.all([getMe(), orgPage<OrgEvent[]>("/v1/events")]);
  const stats = await Promise.all(events.slice(0, 24).map((e) => orgPage<Stats>(`/v1/events/${e.id}/stats`).catch(() => null)));
  void c;
  const waiting = await orgPage<ToConfirm[]>("/v1/me/to-confirm");
  return (
    <>
      <div className="pagehead">
        <div>
          <h1>Mes événements</h1>
          <p className="muted">{events.length ? `${events.length} événement${events.length > 1 ? "s" : ""}` : "Commencez par créer votre premier événement."}</p>
        </div>
        <Link className="btn btn-primary" href="/app/evenements/nouveau">Nouvel événement</Link>
      </div>
      {waiting.map((w) => (
        <p key={`${w.scope}-${w.id}`} className="msg msg-info" role="status">
          <Link href={w.scope === "event" ? `/app/evenements/${w.id}/cagnotte#a-confirmer` : "/app/prestataire/factures#a-confirmer"}>
            <strong>{w.count} paiement{w.count > 1 ? "s" : ""} à confirmer</strong> · {w.title}
          </Link>
        </p>
      ))}
      {me.display_name === "Organisateur" && (
        <p className="msg msg-info">Vos invités et votre comité verront votre nom. <Link href="/app/profil">Indiquez-le maintenant</Link>.</p>
      )}
      {!events.length ? (
        <Empty title="Aucun événement pour l'instant">
          <p>Créez un mariage, un baptême, un hommage ou un événement d&apos;entreprise : vous ajoutez vos invités, ils reçoivent leur invitation sur WhatsApp et répondent d&apos;un clic.</p>
          <Link className="btn btn-primary" href="/app/evenements/nouveau">Créer mon premier événement</Link>
        </Empty>
      ) : (
        <ul className="cards">
          {events.map((e, i) => {
            const s = stats[i];
            const [words, cls] = statusOf(EVENT_STATUS, e.status);
            return (
              <li key={e.id} className={e.tone === "hommage" ? "card card-hommage" : "card"}>
                <Link href={`/app/evenements/${e.id}`} className="card-link">
                  <div className="card-top">
                    <span className="muted">{label(KIND, e.kind, "Événement")}</span>
                    <Chip label={words} cls={cls} />
                  </div>
                  <h2>{e.title}</h2>
                  <p className="muted">{[e.host_names, e.starts_on ? dateLong(e.starts_on) : null, e.city].filter(Boolean).join(" · ")}</p>
                  {s && (
                    <p className="card-nums">
                      <span><strong>{s.guests}</strong> invité{s.guests > 1 ? "s" : ""}</span>
                      <span><strong>{s.rsvp.yes.guests}</strong> réponse{s.rsvp.yes.guests > 1 ? "s" : ""} « oui »</span>
                      {s.cagnotte && CAN.money(e.my_role) && <span><strong>{new Intl.NumberFormat("fr-FR").format(s.cagnotte.gross_xof)}</strong>&nbsp;FCFA</span>}
                    </p>
                  )}
                  {e.my_role && e.my_role !== "owner" && <p className="muted">Votre rôle : {label(ROLE, e.my_role)}</p>}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
