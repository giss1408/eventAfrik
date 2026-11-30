import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { addWalletAction, decideTransferAction, removeWalletAction } from "@/app/app/direct-actions";
import { Incoming } from "@/components/direct/Incoming";
import { Wallets } from "@/components/direct/Wallets";
import { Chip, Empty } from "@/components/org/ui";
import type { IncomingTransfer, Wallet } from "@/lib/direct";
import { fcfa } from "@/lib/format";
import { FULFILLMENT, INVOICE_STATUS } from "@/lib/labels";
import { getMyVendor, orgPage } from "@/lib/org";
import type { InvoiceRow, VendorOverview } from "@/lib/org-types";
import { label, statusOf } from "@/lib/server-values";

export const metadata: Metadata = { title: "Factures" };

export default async function Invoices() {
  if (!(await getMyVendor())) redirect("/app/prestataire");
  const { items } = await orgPage<{ items: InvoiceRow[] }>("/v1/vendor/invoices");
  const { direct: on } = await orgPage<VendorOverview>("/v1/vendor/overview");
  const inbox = (status: string) => orgPage<{ items: IncomingTransfer[] }>(`/v1/vendor/transfers?status=${status}`).then((r) => r.items);
  const direct = on ? await Promise.all([orgPage<Wallet[]>("/v1/vendor/wallets"), inbox("declared"), inbox("succeeded")]) : null;
  return (
    <>
    {direct && <Incoming waiting={direct[1]} confirmed={direct[2]} decide={(ref, what) => decideTransferAction.bind(null, { vendor: true }, ref, what)} />}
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
              const [words, cls] = statusOf(INVOICE_STATUS, i.status);
              return (
                <tr key={i.id}>
                  <td data-label="Facture"><div><Link href={`/app/prestataire/factures/${i.id}`}><strong>{i.number}</strong></Link><span className="muted block">{i.subject}</span></div></td>
                  <td data-label="Client">{i.client_name}</td>
                  <td data-label="Reste à payer"><div>{fcfa(i.remaining_xof)}<span className="muted block">sur {fcfa(i.total_xof)}</span></div></td>
                  <td data-label="Paiement"><Chip label={words} cls={cls} /></td>
                  <td data-label="Commande">{label(FULFILLMENT, i.fulfillment)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
    {direct && <Wallets wallets={direct[0]} canManage add={addWalletAction.bind(null, { vendor: true })} remove={(w) => removeWalletAction.bind(null, { vendor: true }, w)} note="Vos clients envoient l'argent directement sur ce numéro, et vous confirmez ce que vous recevez." />}
    </>
  );
}
