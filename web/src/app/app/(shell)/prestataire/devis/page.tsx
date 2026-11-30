import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Chip, Empty, Tile } from "@/components/org/ui";
import { dateLong, fcfa } from "@/lib/format";
import { QUOTE_STATUS } from "@/lib/labels";
import { getMyVendor, orgPage } from "@/lib/org";
import type { QuoteRow, VendorOverview } from "@/lib/org-types";
import { statusOf } from "@/lib/server-values";

export const metadata: Metadata = { title: "Devis" };

export default async function Quotes() {
  if (!(await getMyVendor())) redirect("/app/prestataire");
  const [o, list] = await Promise.all([orgPage<VendorOverview>("/v1/vendor/overview"), orgPage<{ items: QuoteRow[] }>("/v1/vendor/quotes?limit=100")]);
  return (
    <>
      {!o.verified && <p className="msg msg-info">Vous pouvez préparer vos devis dès maintenant. L&apos;envoi à vos clients est possible une fois votre profil vérifié par l&apos;équipe eventAfrik.</p>}
      <div className="tiles">
        <Tile label="En attente de réponse" value={o.awaiting_answer} hint={o.drafts ? `${o.drafts} brouillon${o.drafts > 1 ? "s" : ""}` : undefined} />
        <Tile label="Factures à régler" value={o.open_invoices} hint={`${fcfa(o.owed_by_clients_xof)} dus par vos clients`} />
        <Tile label="Encaissé en ligne" value={fcfa(o.collected_online_net_xof)} hint="Net, après la commission de 8 %" />
      </div>
      <section className="panel">
        <div className="sectionhead">
          <h2>Mes devis</h2>
          <Link className="btn btn-primary" href="/app/prestataire/devis/nouveau">Nouveau devis</Link>
        </div>
        {!list.items.length ? (
          <Empty title="Aucun devis pour l'instant">
            <p>Créez un devis, envoyez-le à votre client sur WhatsApp : il l&apos;accepte d&apos;un clic, verse l&apos;acompte, et la facture se crée toute seule.</p>
          </Empty>
        ) : (
          <table className="table">
            <thead><tr><th>Devis</th><th>Client</th><th>Total</th><th>Statut</th></tr></thead>
            <tbody>
              {list.items.map((q) => {
                const [label, cls] = statusOf(QUOTE_STATUS, q.status);
                return (
                  <tr key={q.id}>
                    <td data-label="Devis"><div><Link href={`/app/prestataire/devis/${q.id}`}><strong>{q.number}</strong></Link><span className="muted block">{q.subject}</span></div></td>
                    <td data-label="Client"><div>{q.client_name}{q.event_date && <span className="muted block">{dateLong(q.event_date)}</span>}</div></td>
                    <td data-label="Total">{fcfa(q.total_xof)}</td>
                    <td data-label="Statut"><Chip label={label} cls={cls} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
