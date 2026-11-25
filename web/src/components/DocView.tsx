import "./doc.css";
import { dateLong, fcfa } from "@/lib/format";
import type { DocLine } from "@/lib/org-types";

export interface DocData {
  kind: "quote" | "invoice";
  number: string;
  vendorName: string;
  vendorCity?: string;
  vendorPhone?: string;
  clientName: string;
  subject: string;
  eventDate: string | null;
  validUntil?: string | null;
  lines: DocLine[];
  subtotal: number;
  vat: number;
  vatBps: number;
  total: number;
  depositBps?: number;
  deposit?: number;
  notes: string | null;
  badge?: string;
  paid?: number;
  quoteNumber?: string;
}

/** The paper document. Totals shown are the ones the server computed and stored; nothing is recomputed here. */
export function DocView({ d }: { d: DocData }) {
  const title = d.kind === "quote" ? "Devis" : "Facture";
  return (
    <article className="doc" aria-label={`${title} ${d.number}`}>
      <div className="doc-top">
        <div>
          <p className="doc-vendor">{d.vendorName}</p>
          {d.vendorCity && <p className="doc-muted">{d.vendorCity}</p>}
          {d.vendorPhone && <p className="doc-muted">{d.vendorPhone}</p>}
        </div>
        <div className="doc-meta">
          <h1>{title} {d.number}</h1>
          {d.kind === "invoice" && d.quoteNumber && <span className="doc-muted">Selon devis {d.quoteNumber}</span>}
          {d.kind === "quote" && d.validUntil && <span className="doc-muted">Valable jusqu&apos;au {dateLong(d.validUntil)}</span>}
          {d.badge && <span className="doc-badge">{d.badge}</span>}
        </div>
      </div>
      <div className="doc-parties">
        <div><h2>Client</h2><p>{d.clientName}</p></div>
        <div><h2>Objet</h2><p className="doc-subject">{d.subject}</p>{d.eventDate && <p className="doc-muted">Date : {dateLong(d.eventDate)}</p>}</div>
      </div>
      <table className="doc-lines">
        <thead><tr><th>Désignation</th><th className="n">Qté</th><th className="n">Prix unitaire</th><th className="n">Montant</th></tr></thead>
        <tbody>
          {d.lines.map((l, i) => (
            <tr key={i}>
              <td>{l.description}</td>
              <td className="n" data-label="Quantité :">{l.quantity}</td>
              <td className="n" data-label="Prix :">{fcfa(l.unit_price_xof)}</td>
              <td className="n" data-label="Montant :"><strong>{fcfa(l.amount_xof)}</strong></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="doc-totals">
        {d.vatBps > 0 && <div><span>Total HT</span><span>{fcfa(d.subtotal)}</span></div>}
        {d.vatBps > 0 && <div><span>TVA {d.vatBps / 100} %</span><span>{fcfa(d.vat)}</span></div>}
        <div className="grand"><span>{d.vatBps > 0 ? "Total TTC" : "Total"}</span><span>{fcfa(d.total)}</span></div>
        {d.kind === "quote" && d.deposit !== undefined && d.deposit > 0 && <div className="doc-muted"><span>Acompte demandé ({(d.depositBps ?? 0) / 100} %)</span><span>{fcfa(d.deposit)}</span></div>}
        {d.kind === "invoice" && d.paid !== undefined && (
          <>
            <div className="doc-muted"><span>Déjà réglé</span><span>{fcfa(d.paid)}</span></div>
            <div><strong>Reste à payer</strong><strong>{fcfa(d.total - d.paid)}</strong></div>
          </>
        )}
      </div>
      {d.notes && <p className="doc-note">{d.notes}</p>}
    </article>
  );
}
