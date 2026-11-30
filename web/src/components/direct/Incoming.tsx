import { ActionForm } from "@/components/org/ActionForm";
import { Chip } from "@/components/org/ui";
import type { IncomingTransfer } from "@/lib/direct";
import type { FormState } from "@/lib/form-state";
import { fcfa } from "@/lib/format";
import { PROVIDER } from "@/lib/labels";
import { label } from "@/lib/server-values";

type Decide = (ref: string, what: "confirm" | "not-received") => (prev: FormState, form: FormData) => Promise<FormState>;

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Africa/Abidjan" }) : "");

/** The recipient's inbox: "X says she sent you this: look at your Mobile Money account, then answer." Then the thank-you, one tap. */
export function Incoming({ waiting, confirmed, decide }: { waiting: IncomingTransfer[]; confirmed: IncomingTransfer[]; decide: Decide }) {
  const thanks = [...confirmed].sort((a, b) => (b.decided_at ?? "").localeCompare(a.decided_at ?? "")).filter((t) => t.thank_you).slice(0, 10);
  if (!waiting.length && !thanks.length) return null;
  return (
    <section className="panel" id="a-confirmer">
      {waiting.length > 0 && (
        <>
          <h2>{waiting.length} paiement{waiting.length > 1 ? "s" : ""} à confirmer</h2>
          <p className="msg msg-info">Ouvrez votre application Mobile Money et vérifiez que l&apos;argent est bien arrivé <strong>avant</strong> de confirmer. Un SMS transféré ou une capture d&apos;écran ne suffit pas.</p>
          <ul className="wdlist">
            {waiting.map((t) => (
              <li key={t.ref} className="wd">
                <div className="wd-top">
                  <strong>{t.from_name ?? "Anonyme"} dit vous avoir envoyé {fcfa(t.amount_xof)}</strong>
                  <Chip label="En attente" cls="chip-draft" />
                </div>
                <p className="muted">{label(PROVIDER, t.operator)} vers {t.to_number} ({t.holder_name}) · depuis {t.from_phone ?? "numéro inconnu"} · {when(t.declared_at)}</p>
                <p className="muted">Référence {t.reference}{t.invoice_number ? ` · facture ${t.invoice_number}` : ""}{t.txn_id ? ` · transaction ${t.txn_id}` : ""}</p>
                {t.duplicate_txn && <p className="msg msg-error">Ce numéro de transaction apparaît sur plusieurs paiements : vérifiez qu&apos;il y a bien autant de versements.</p>}
                {t.mine ? (
                  <div className="actions">
                    <ActionForm bare action={decide(t.ref, "confirm")} submit="J'ai bien reçu l'argent" />
                    <ActionForm bare action={decide(t.ref, "not-received")} submit="Je ne trouve rien" variant="quiet" />
                  </div>
                ) : <p className="hint">Seule la personne qui détient ce numéro peut répondre.</p>}
              </li>
            ))}
          </ul>
        </>
      )}
      {thanks.length > 0 && (
        <>
          <h2>Remercier</h2>
          <p className="muted">Le message est déjà écrit : il part de votre WhatsApp quand vous touchez « Envoyer ».</p>
          <ul className="wdlist">
            {thanks.map((t) => (
              <li key={t.ref} className="wd">
                <div className="wd-top"><strong>{t.from_name ?? "Anonyme"} · {fcfa(t.amount_xof)}</strong><Chip label="Reçu" cls="chip-ok" /></div>
                <div className="actions"><a className="btn btn-wa" href={t.thank_you!.whatsapp_link} target="_blank" rel="noopener noreferrer">Remercier sur WhatsApp</a></div>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
