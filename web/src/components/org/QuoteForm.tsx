"use client";

import { useActionState, useState } from "react";
import type { FormState } from "@/lib/form-state";
import { fcfa } from "@/lib/format";
import { previewTotals } from "@/lib/lines";
import type { QuoteRow } from "@/lib/org-types";
import { useFormMemory } from "@/lib/use-form-memory";

interface Row { desc: string; qty: string; price: string }
const EMPTY: Row = { desc: "", qty: "1", price: "" };
const asNum = (s: string) => Number(s.replace(/[\s  ]/g, "")) || 0;

export function QuoteForm({ action, quote }: { action: (prev: FormState, form: FormData) => Promise<FormState>; quote?: QuoteRow }) {
  const [state, run, pending] = useActionState<FormState, FormData>(action, {});
  const { ref, remember } = useFormMemory(state);
  const [rows, setRows] = useState<Row[]>(quote?.lines?.length ? quote.lines.map((l) => ({ desc: l.description, qty: String(l.quantity), price: String(l.unit_price_xof) })) : [{ ...EMPTY }, { ...EMPTY }]);
  const [vat, setVat] = useState((quote?.vat_bps ?? 0) > 0);
  const t = previewTotals(rows.map((r) => ({ quantity: asNum(r.qty), price: asNum(r.price) })), vat ? 1800 : 0);
  const set = (i: number, k: keyof Row, v: string) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, [k]: v } : r)));

  return (
    <form ref={ref} action={(fd) => { remember(fd); run(fd); }} className="stack stack-lg">
      <div className="row">
        <div className="field">
          <label htmlFor="client_name">Nom du client</label>
          <input id="client_name" name="client_name" required minLength={2} maxLength={80} defaultValue={quote?.client_name} placeholder="Awa Koné" />
        </div>
        <div className="field">
          <label htmlFor="client_phone">WhatsApp du client</label>
          <input id="client_phone" name="client_phone" type="tel" inputMode="tel" defaultValue={quote?.client_phone_full ?? ""} placeholder="07 01 02 03 04" />
          <p className="hint">Pour lui envoyer le devis en un clic sur WhatsApp. Sans numéro, vous partagez le lien vous-même.</p>
        </div>
      </div>
      <div className="field">
        <label htmlFor="subject">Objet du devis</label>
        <input id="subject" name="subject" required minLength={3} maxLength={160} defaultValue={quote?.subject} placeholder="Buffet mariage du 11 juillet, 200 personnes" />
      </div>
      <div className="row">
        <div className="field">
          <label htmlFor="event_date">Date de la prestation (facultatif)</label>
          <input id="event_date" type="date" name="event_date" defaultValue={quote?.event_date ?? ""} />
        </div>
        <div className="field">
          <label htmlFor="valid_until">Devis valable jusqu&apos;au (facultatif)</label>
          <input id="valid_until" type="date" name="valid_until" defaultValue={quote?.valid_until ?? ""} />
        </div>
      </div>

      <fieldset className="stack">
        <legend>Prestations</legend>
        <div className="qlines">
          <div className="qhead" aria-hidden="true"><span>Désignation</span><span>Qté</span><span>Prix unitaire (FCFA)</span><span /></div>
          {rows.map((r, i) => (
            <div key={i} className="qrow">
              <input name="line_desc" aria-label={`Ligne ${i + 1} : désignation`} value={r.desc} onChange={(e) => set(i, "desc", e.target.value)} maxLength={200} placeholder={i === 0 ? "Buffet ivoirien (par personne)" : ""} />
              <input name="line_qty" aria-label={`Ligne ${i + 1} : quantité`} inputMode="numeric" value={r.qty} onChange={(e) => set(i, "qty", e.target.value)} />
              <input name="line_price" aria-label={`Ligne ${i + 1} : prix unitaire`} inputMode="numeric" value={r.price} onChange={(e) => set(i, "price", e.target.value)} placeholder={i === 0 ? "4 500" : ""} />
              <button type="button" className="btn btn-quiet btn-sm" aria-label={`Retirer la ligne ${i + 1}`} onClick={() => setRows((rs) => (rs.length > 1 ? rs.filter((_, j) => j !== i) : rs))}>×</button>
            </div>
          ))}
        </div>
        <p><button type="button" className="btn btn-quiet btn-sm" onClick={() => setRows((rs) => (rs.length < 50 ? [...rs, { ...EMPTY }] : rs))}>Ajouter une ligne</button></p>
      </fieldset>

      <div className="row">
        <label className="check">
          <input type="checkbox" name="vat" checked={vat} onChange={(e) => setVat(e.target.checked)} />
          <span>Ajouter la TVA (18 %)</span>
        </label>
        <div className="field">
          <label htmlFor="deposit_pct">Acompte demandé</label>
          <select id="deposit_pct" name="deposit_pct" defaultValue={String((quote?.deposit_bps ?? 3000) / 100)}>
            {[0, 20, 30, 40, 50, 100].map((p) => <option key={p} value={p}>{p === 0 ? "Pas d'acompte" : p === 100 ? "Tout à l'acceptation (100 %)" : `${p} %`}</option>)}
          </select>
        </div>
      </div>
      <div className="qtotal" aria-live="polite">
        {vat && <p><span>Total HT</span><span>{fcfa(t.subtotal)}</span></p>}
        {vat && <p><span>TVA 18 %</span><span>{fcfa(t.vat)}</span></p>}
        <p className="grand"><span>{vat ? "Total TTC" : "Total"}</span><span>{fcfa(t.total)}</span></p>
        <p className="hint">Aperçu : le montant définitif est calculé à l&apos;enregistrement.</p>
      </div>

      <div className="field">
        <label htmlFor="notes">Conditions et remarques (facultatif)</label>
        <textarea id="notes" name="notes" rows={3} maxLength={1000} defaultValue={quote?.notes ?? ""} placeholder="Solde à régler le jour de la livraison. Annulation gratuite jusqu'à 7 jours avant." />
      </div>
      {state.error && <p className="msg msg-error" role="alert">{state.error}</p>}
      {state.ok && state.notice && <p className="msg msg-ok" role="status">{state.notice}</p>}
      <button className="btn btn-primary" disabled={pending}>{pending ? "Un instant…" : quote ? "Enregistrer le devis" : "Créer le devis"}</button>
    </form>
  );
}
