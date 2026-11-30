import type { Metadata } from "next";
import Link from "next/link";
import { deleteQuoteAction, duplicateQuoteAction, sendQuoteAction, updateQuoteAction, withdrawQuoteAction } from "@/app/app/doc-actions";
import { DocView } from "@/components/DocView";
import { ActionForm } from "@/components/org/ActionForm";
import { CopyButton } from "@/components/org/CopyButton";
import { QuoteForm } from "@/components/org/QuoteForm";
import { PrintButton } from "@/components/ReceiptLive";
import { Chip } from "@/components/org/ui";
import { QUOTE_STATUS } from "@/lib/labels";
import { getMyVendor, orgPage, parseId } from "@/lib/org";
import type { QuoteRow } from "@/lib/org-types";
import { redirect } from "next/navigation";
import { statusOf } from "@/lib/server-values";

export const metadata: Metadata = { title: "Devis" };

export default async function QuotePage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ cree?: string }> }) {
  const v = await getMyVendor();
  if (!v) redirect("/app/prestataire");
  const id = parseId((await params).id);
  const q = await orgPage<QuoteRow>(`/v1/vendor/quotes/${id}`);
  const fresh = (await searchParams).cree === "1";
  const [label, cls] = statusOf(QUOTE_STATUS, q.status);
  return (
    <>
      <p><Link href="/app/prestataire/devis" className="back">← Devis</Link></p>
      <div className="pagehead">
        <div><h2>{q.number}</h2><p className="muted">{q.client_name}</p></div>
        <Chip label={label} cls={cls} />
      </div>
      {fresh && <p className="msg msg-ok" role="status">Brouillon créé. Relisez-le, puis envoyez-le à votre client.</p>}

      {q.status === "draft" ? (
        <>
          <section className="panel">
            <h2>Modifier le devis</h2>
            <QuoteForm action={updateQuoteAction.bind(null, id)} quote={q} />
          </section>
          <section className="panel">
            <h2>Envoyer à votre client</h2>
            {v.status !== "verified" ? (
              <p className="msg msg-info">L&apos;envoi sera possible quand l&apos;équipe eventAfrik aura vérifié votre profil.</p>
            ) : (
              <p className="muted">Le client reçoit un lien : il lit le devis, l&apos;accepte d&apos;un clic et règle l&apos;acompte. Une fois envoyé, le devis n&apos;est plus modifiable (vous pouvez le retirer pour le changer).</p>
            )}
            {v.status === "verified" && <ActionForm action={sendQuoteAction.bind(null, id)} submit="Préparer l'envoi" />}
            <ActionForm bare action={duplicateQuoteAction.bind(null, id)} submit="Dupliquer" variant="quiet" />
            <details className="danger-zone"><summary>Supprimer ce brouillon</summary><ActionForm action={deleteQuoteAction.bind(null, id)} submit="Oui, supprimer" variant="danger" /></details>
          </section>
        </>
      ) : (
        <>
          {q.link && (
            <section className="panel">
              <h2>{q.status === "sent" ? "Envoyez ce devis à votre client" : "Lien du devis"}</h2>
              <p className="linkbox"><code>{q.link}</code></p>
              <div className="actions">
                {q.status === "sent" && q.whatsapp_link && <a className="btn btn-wa" href={q.whatsapp_link} target="_blank" rel="noopener noreferrer">Envoyer sur WhatsApp</a>}
                <CopyButton text={q.link} />
                <a className="btn btn-quiet btn-sm" href={q.link} target="_blank" rel="noopener noreferrer">Voir comme le client</a>
              </div>
              {q.status === "sent" && !q.whatsapp_link && <p className="hint">Pas de numéro WhatsApp pour ce client : copiez le lien et envoyez-le vous-même.</p>}
            </section>
          )}
          {q.status === "accepted" && q.invoice_id && (
            <p className="msg msg-ok">Accepté par {q.accepted_name}. <Link href={`/app/prestataire/factures/${q.invoice_id}`}>Voir la facture</Link>.</p>
          )}
          {q.status === "declined" && <p className="msg msg-info">Le client a refusé ce devis. Vous pouvez le dupliquer pour en proposer une nouvelle version.</p>}
          {q.status === "expired" && <p className="msg msg-info">La date de validité est passée : le client ne peut plus l&apos;accepter. Dupliquez-le avec une nouvelle date.</p>}
          <DocView d={{ kind: "quote", number: q.number, vendorName: v.business_name, vendorCity: v.city, vendorPhone: v.contact_phone, clientName: q.client_name, subject: q.subject, eventDate: q.event_date, validUntil: q.valid_until,
            lines: q.lines ?? [], subtotal: q.subtotal_xof, vat: q.vat_xof, vatBps: q.vat_bps, total: q.total_xof, depositBps: q.deposit_bps, deposit: q.deposit_xof, notes: q.notes }} />
          <div className="actions">
            {q.status === "sent" && <ActionForm bare action={withdrawQuoteAction.bind(null, id)} submit="Retirer pour modifier" variant="quiet" />}
            <ActionForm bare action={duplicateQuoteAction.bind(null, id)} submit="Dupliquer" variant="quiet" />
            <PrintButton />
          </div>
        </>
      )}
    </>
  );
}
