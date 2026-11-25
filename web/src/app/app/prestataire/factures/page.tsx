import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Chip, Empty } from "@/components/org/ui";
import { fcfa } from "@/lib/format";
import { FULFILLMENT, INVOICE_STATUS } from "@/lib/labels";
import { getMyVendor, orgPage } from "@/lib/org";
import type { InvoiceRow } from "@/lib/org-types";

export const metadata: Metadata = { title: "Factures" };

export default async function Invoices() {
  if (!(await getMyVendor())) redirect("/app/prestataire");
  const { items } = await orgPage<{ items: InvoiceRow[] }>("/v1/vendor/invoices");
  return (
    <section className="panel">
      <h2>Mes factures</h2>
      <p className="muted">Une facture se crée automatiquement quand un client accepte un devis.</p>
      {!items.length ? (
        <Empty title="Aucune facture pour l'instant"><p>Elles apparaissent ici dès qu&apos;un client accepte l&apos;un de vos devis.</p></Empty>
      ) : (
        <table className="table">
          <thead><tr><th>Facture</th><th>Client</th><th>Reste à payer</th><th>Paiement</th><th>Commande</th></tr></thead>
          <tbody>
            {items.map((i) => {
              const [label, cls] = INVOICE_STATUS[i.status]!;
              return (
                <tr key={i.id}>
                  <td data-label="Facture"><div><Link href={`/app/prestataire/factures/${i.id}`}><strong>{i.number}</strong></Link><span className="muted block">{i.subject}</span></div></td>
                  <td data-label="Client">{i.client_name}</td>
                  <td data-label="Reste à payer"><div>{fcfa(i.remaining_xof)}<span className="muted block">sur {fcfa(i.total_xof)}</span></div></td>
                  <td data-label="Paiement"><Chip label={label} cls={cls} /></td>
                  <td data-label="Commande">{FULFILLMENT[i.fulfillment]}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}
