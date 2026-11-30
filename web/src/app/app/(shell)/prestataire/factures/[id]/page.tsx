import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { fulfillmentAction, recordPaymentAction } from "@/app/app/doc-actions";
import { DocView } from "@/components/DocView";
import { ActionForm } from "@/components/org/ActionForm";
import { CopyButton } from "@/components/org/CopyButton";
import { PrintButton } from "@/components/ReceiptLive";
import { Chip } from "@/components/org/ui";
import { fcfa } from "@/lib/format";
import { FULFILLMENT, INVOICE_STATUS, PAY_KIND, PAY_STATE } from "@/lib/labels";
import { getMyVendor, orgPage, parseId } from "@/lib/org";
import type { InvoiceRow } from "@/lib/org-types";
import { label, statusOf } from "@/lib/server-values";

export const metadata: Metadata = { title: "Facture" };
const STEPS: [InvoiceRow["fulfillment"], string][] = [["received", "Commande reçue"], ["preparing", "En préparation"], ["delivered", "Livrée"]];

export default async function InvoicePage({ params }: { params: Promise<{ id: string }> }) {
  const v = await getMyVendor();
  if (!v) redirect("/app/prestataire");
  const id = parseId((await params).id);
  const i = await orgPage<InvoiceRow>(`/v1/vendor/invoices/${id}`);
  const [words, cls] = statusOf(INVOICE_STATUS, i.status);
  const at = STEPS.findIndex((s) => s[0] === i.fulfillment);
  return (
    <>
      <p><Link href="/app/prestataire/factures" className="back">← Factures</Link></p>
      <div className="pagehead">
        <div><h2>{i.number}</h2><p className="muted">{i.client_name} · selon le devis <Link href={`/app/prestataire/devis/${i.quote_id}`}>{i.quote_number}</Link></p></div>
        <Chip label={words} cls={cls} />
      </div>

      <section className="panel">
        <h2>Avancement de la commande</h2>
        <ol className="steps" aria-label="Avancement">
          {STEPS.map(([k, text], n) => <li key={k} className={n < at ? "done" : n === at ? "now" : ""} aria-current={n === at ? "step" : undefined}><span className="dot" aria-hidden="true">{n < at ? "✓" : n + 1}</span>{text}</li>)}
        </ol>
        <p className="muted">Votre client voit cet avancement sur son lien.</p>
        <div className="actions">
          {i.fulfillment === "received" && <ActionForm bare action={fulfillmentAction.bind(null, id, "preparing")} submit="Passer en préparation" />}
          {i.fulfillment !== "delivered" && <ActionForm bare action={fulfillmentAction.bind(null, id, "delivered")} submit="Marquer comme livrée" variant={i.fulfillment === "received" ? "quiet" : "primary"} />}
          {i.link && <CopyButton text={i.link} label="Copier le lien du client" />}
        </div>
      </section>

      <section className="tiles">
        <div className="tile"><p className="tile-label">Total</p><p className="tile-value">{fcfa(i.total_xof)}</p></div>
        <div className="tile"><p className="tile-label">Déjà réglé</p><p className="tile-value">{fcfa(i.paid_xof)}</p><p className="tile-hint">{i.deposit_paid ? "Acompte réglé" : `Acompte demandé : ${fcfa(i.deposit_xof)}`}</p></div>
        <div className="tile"><p className="tile-label">Reste à payer</p><p className="tile-value">{fcfa(i.remaining_xof)}</p></div>
      </section>

      <section className="panel">
        <h2>Paiements</h2>
        {!i.payments?.length ? <p className="muted">Aucun paiement pour l&apos;instant.</p> : (
          <table className="table">
            <thead><tr><th>Date</th><th>Type</th><th>Montant</th><th>Statut</th></tr></thead>
            <tbody>
              {i.payments.map((p) => {
                const [pl, pc] = statusOf(PAY_STATE, p.status);
                return (
                  <tr key={p.id}>
                    <td data-label="Date">{new Date(p.completed_at ?? p.created_at).toLocaleDateString("fr-FR")}</td>
                    <td data-label="Type"><div>{label(PAY_KIND, p.kind, "Paiement")}<span className="muted block">{p.online ? "En ligne" : p.note ? `Hors plateforme · ${p.note}` : "Hors plateforme"}</span></div></td>
                    <td data-label="Montant"><div>{fcfa(p.amount_xof)}{p.status === "succeeded" && p.fee_xof > 0 && <span className="muted block">net {fcfa(p.net_xof)} (commission {fcfa(p.fee_xof)})</span>}</div></td>
                    <td data-label="Statut"><Chip label={pl} cls={pc} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
        {i.status === "open" && (
          <details className="more">
            <summary>Enregistrer un paiement reçu en espèces ou hors plateforme</summary>
            <ActionForm action={recordPaymentAction.bind(null, id)} submit="Enregistrer le paiement" reset>
              <div className="row">
                <div className="field"><label htmlFor="pay-amount">Montant reçu (FCFA)</label><input id="pay-amount" name="amount" inputMode="numeric" required /></div>
                <div className="field"><label htmlFor="pay-kind">Il s&apos;agit de</label>
                  <select id="pay-kind" name="kind" defaultValue={i.deposit_paid ? "balance" : "deposit"}><option value="deposit">L&apos;acompte</option><option value="balance">Du solde</option><option value="other">Autre</option></select></div>
              </div>
              <div className="field"><label htmlFor="pay-note">Précision (facultatif)</label><input id="pay-note" name="note" maxLength={120} placeholder="Espèces remises à la livraison" /></div>
              <p className="hint">Aucune commission n&apos;est prélevée sur ce paiement. Il ne peut pas dépasser ce qui reste dû.</p>
            </ActionForm>
          </details>
        )}
      </section>

      <DocView d={{ kind: "invoice", number: i.number, quoteNumber: i.quote_number, vendorName: v.business_name, vendorCity: v.city, vendorPhone: v.contact_phone, clientName: i.client_name, subject: i.subject, eventDate: i.event_date,
        lines: i.lines ?? [], subtotal: i.subtotal_xof ?? i.total_xof, vat: i.vat_xof ?? 0, vatBps: i.vat_bps ?? 0, total: i.total_xof, notes: null, paid: i.paid_xof, badge: label(FULFILLMENT, i.fulfillment) }} />
      <p><PrintButton /></p>
    </>
  );
}
