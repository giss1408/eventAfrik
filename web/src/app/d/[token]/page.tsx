import type { Metadata } from "next";
import { acceptDealAction, declineDealAction, payDealAction, sandboxSettleDealAction } from "@/app/deal-actions";
import { DocView } from "@/components/DocView";
import { Footer } from "@/components/Footer";
import { GuestForm } from "@/components/GuestForm";
import { PrintButton, ReceiptLive } from "@/components/ReceiptLive";
import { ToneShell } from "@/components/ToneShell";
import { getDeal, getDealPayment } from "@/lib/api";
import { dateLong, dayLong, fcfa, hour, waLink } from "@/lib/format";
import { FULFILLMENT, PROVIDER } from "@/lib/labels";
import { label, paymentState, type PaymentState } from "@/lib/server-values";

type Props = { params: Promise<{ token: string }>; searchParams: Promise<{ p?: string }> };
export const metadata: Metadata = { title: "Votre devis" };
const STEPS = ["received", "preparing", "delivered"] as const;
const PAYMENT_WORDS: Record<PaymentState, string> = {
  paid: "reçu", pending: "en attente", declared: "à confirmer", disputed: "pas encore retrouvé", expired: "expiré", failed: "échoué", unknown: "en cours de vérification",
};

export default async function DealPage({ params, searchParams }: Props) {
  const { token } = await params;
  const d = await getDeal(token);
  const refParam = (await searchParams).p;
  const pay = refParam && /^[A-Z2-9]{8,20}$/.test(refParam) ? await getDealPayment(refParam) : null;
  const { quote: q, invoice: inv, vendor } = d;
  const tz = "Africa/Abidjan";
  const doc = inv
    ? <DocView d={{ kind: "invoice", number: inv.number, quoteNumber: q.number, vendorName: vendor.business_name, vendorCity: vendor.city, vendorPhone: vendor.contact_phone, clientName: q.client_name, subject: q.subject, eventDate: q.event_date,
        lines: q.lines, subtotal: q.subtotal_xof, vat: q.vat_xof, vatBps: q.vat_bps, total: q.total_xof, notes: q.notes, paid: inv.paid_xof, badge: inv.status === "paid" ? "Payée" : undefined }} />
    : <DocView d={{ kind: "quote", number: q.number, vendorName: vendor.business_name, vendorCity: vendor.city, vendorPhone: vendor.contact_phone, clientName: q.client_name, subject: q.subject, eventDate: q.event_date, validUntil: q.valid_until,
        lines: q.lines, subtotal: q.subtotal_xof, vat: q.vat_xof, vatBps: q.vat_bps, total: q.total_xof, depositBps: q.deposit_bps, deposit: q.deposit_xof, notes: q.notes }} />;
  const step = inv ? STEPS.indexOf(inv.fulfillment) : -1;
  const payState = pay ? paymentState(pay.status) : null;
  // direct payments: which of the vendor's numbers, and the client's own number when the quote has none
  const choice = (id: string) => inv?.direct ? (
    <>
      {(inv.operators?.length ?? 0) > 1 ? (
        <div className="field"><label htmlFor={`op-${id}`}>Payer avec</label>
          <select id={`op-${id}`} name="operator" required defaultValue=""><option value="" disabled>Choisir</option>{inv.operators!.map((o) => <option key={o} value={o}>{label(PROVIDER, o)}</option>)}</select>
        </div>
      ) : <input type="hidden" name="operator" value={inv.operators?.[0] ?? ""} />}
      {inv.needs_phone && <div className="field"><label htmlFor={`tel-${id}`}>Votre numéro Mobile Money</label><input id={`tel-${id}`} name="payer_phone" type="tel" inputMode="tel" autoComplete="tel" required placeholder="07 01 02 03 04" /></div>}
    </>
  ) : null;

  return (
    <ToneShell tone="joyful">
      <ReceiptLive pending={payState === "pending" || payState === "declared" || payState === "unknown"} />
      <main className="plain">
        <div className="wrap deal">
          <h1 className="plain-title">{inv ? `Facture ${inv.number}` : `Devis ${q.number}`}</h1>
          <p className="lead">{vendor.business_name}{vendor.city ? `, ${vendor.city}` : ""}</p>

          {pay && (
            <section className="notice-block" aria-live="polite">
              {pay.status === "succeeded" ? (
                <>
                  <h2>Paiement reçu, merci !</h2>
                  <p>{fcfa(pay.amount_xof)} · reçu n° <strong>{pay.receipt_number}</strong>{pay.paid_at ? ` · ${dayLong(pay.paid_at, tz)} à ${hour(pay.paid_at, tz)}` : ""}</p>
                </>
              ) : pay.status === "pending" ? (
                <>
                  <h2>En attente de confirmation</h2>
                  <p>Validez le paiement de {fcfa(pay.amount_xof)} sur votre téléphone. Cette page se met à jour toute seule.</p>
                  {process.env.SANDBOX_UI === "1" && <form action={sandboxSettleDealAction.bind(null, token, pay.ref)}><button className="btn btn-quiet">Paiement de test : confirmer</button></form>}
                </>
              ) : pay.status === "disputed" ? (
                <><h2>Montant à vérifier</h2><p>Le montant confirmé par votre opérateur ne correspond pas. Contactez {vendor.business_name} avec cette référence : <strong>{pay.ref}</strong>.</p></>
              ) : payState !== "failed" && payState !== "expired" ? (
                <><h2>Paiement en cours de vérification</h2><p>Nous attendons la réponse. Ne payez pas une deuxième fois. Référence : <strong>{pay.ref}</strong>.</p></>
              ) : (
                <><h2>Le paiement n&apos;a pas abouti</h2><p>Si votre compte a été débité, la confirmation apparaîtra ici dès que votre opérateur la transmet. Sinon, vous pouvez recommencer ci-dessous.</p></>
              )}
            </section>
          )}

          {q.status === "expired" && <p className="notice notice-error" role="alert">Ce devis n&apos;est plus valable{q.valid_until ? ` depuis le ${dateLong(q.valid_until)}` : ""}. Demandez-en un nouveau à {vendor.business_name}.</p>}
          {q.status === "declined" && <p className="notice">Vous avez refusé ce devis.</p>}

          {doc}

          {d.can_accept && (
            <section className="section nopad no-print" aria-labelledby="h-accept">
              <h2 id="h-accept">Accepter ce devis</h2>
              <p className="muted">En acceptant, vous vous engagez sur le montant ci-dessus{q.deposit_xof > 0 ? ` et vous réglez ensuite l'acompte de ${fcfa(q.deposit_xof)}` : ""}. Une facture est créée à votre nom.</p>
              <GuestForm action={acceptDealAction.bind(null, token)} submit="J'accepte ce devis">
                <div className="field"><label htmlFor="name">Votre nom</label><input id="name" name="name" required minLength={2} maxLength={80} defaultValue={q.client_name} autoComplete="name" /></div>
              </GuestForm>
              <details className="decline">
                <summary>Je refuse ce devis</summary>
                <GuestForm action={declineDealAction.bind(null, token)} submit="Oui, je refuse" primary={false} />
              </details>
            </section>
          )}

          {inv && (
            <>
              <section className="section nopad" aria-labelledby="h-progress">
                <h2 id="h-progress">Où en est votre commande</h2>
                <ol className="steps" aria-label="Avancement de la commande">
                  {STEPS.map((k, n) => <li key={k} className={n < step ? "done" : n === step ? "now" : ""} aria-current={n === step ? "step" : undefined}><span className="dot" aria-hidden="true">{n < step ? "✓" : n + 1}</span>{FULFILLMENT[k]}</li>)}
                </ol>
              </section>

              <section className="section nopad no-print" aria-labelledby="h-pay">
                <h2 id="h-pay">Paiement</h2>
                {inv.status === "paid" ? <p className="notice notice-ok">Cette facture est entièrement réglée. Merci !</p> : (
                  <>
                    <p className="lead">Déjà réglé : <strong>{fcfa(inv.paid_xof)}</strong> · Reste à payer : <strong>{fcfa(inv.remaining_xof)}</strong></p>
                    {inv.can_pay ? (
                      <div className="paychoices">
                        {inv.deposit_due_xof > 0 && (
                          <GuestForm action={payDealAction.bind(null, token, "deposit")} submit={`Payer l'acompte · ${fcfa(inv.deposit_due_xof)}`} idempotent>{choice("dep")}</GuestForm>
                        )}
                        <GuestForm action={payDealAction.bind(null, token, "balance")} submit={inv.deposit_due_xof > 0 ? `Tout régler · ${fcfa(inv.remaining_xof)}` : `Payer le solde · ${fcfa(inv.remaining_xof)}`} primary={inv.deposit_due_xof === 0} idempotent>{choice("bal")}</GuestForm>
                      </div>
                    ) : <p className="notice">Le paiement en ligne n&apos;est pas disponible pour le moment. Contactez {vendor.business_name}.</p>}
                    <p className="hint">{inv.direct ? `Vous envoyez l'argent directement à ${vendor.business_name}, qui confirme l'avoir reçu.` : "Paiement par Mobile Money (Wave, Orange Money, MTN MoMo, Moov Money). Vous recevez un reçu."}</p>
                  </>
                )}
                {inv.payments.length > 0 && (
                  <ul className="donors">
                    {inv.payments.map((p) => {
                      const state = PAYMENT_WORDS[paymentState(p.status)];
                      const label = `${p.kind === "deposit" ? "Acompte" : p.kind === "balance" ? "Solde" : "Paiement"} · ${state}`;
                      return <li key={p.ref}><span>{inv.direct && p.status !== "succeeded" ? <a href={`/p/${p.ref}`}>{label}</a> : label}</span><span className="muted">{fcfa(p.amount_xof)}</span></li>;
                    })}
                  </ul>
                )}
              </section>
            </>
          )}

          <div className="actions no-print">
            <PrintButton />
            <a className="btn btn-quiet" href={waLink(vendor.contact_phone, `Bonjour, je vous écris au sujet de ${inv ? `la facture ${inv.number}` : `le devis ${q.number}`}.`)} target="_blank" rel="noopener noreferrer">Écrire à {vendor.business_name}</a>
          </div>
        </div>
      </main>
      <Footer />
    </ToneShell>
  );
}
