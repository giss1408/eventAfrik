import type { Metadata } from "next";
import Link from "next/link";
import { declareTransferAction } from "@/app/direct-actions";
import { PaySteps, TxnField } from "@/components/direct/PaySteps";
import { Footer } from "@/components/Footer";
import { GuestForm } from "@/components/GuestForm";
import { ReceiptLive } from "@/components/ReceiptLive";
import { ToneShell } from "@/components/ToneShell";
import { getTransfer } from "@/lib/api";
import { fcfa } from "@/lib/format";

export const metadata: Metadata = { title: "Votre paiement" };
type Props = { params: Promise<{ ref: string }> };

export default async function Transfer({ params }: Props) {
  const { ref } = await params;
  const t = await getTransfer(ref);
  const tone = t.scope === "contribution" ? t.event.tone : "joyful";
  const to = t.scope === "contribution" ? t.event.host_names : t.invoice.vendor;
  return (
    <ToneShell tone={tone}>
      <ReceiptLive pending={t.status === "declared"} />
      <main className="plain">
        <div className="wrap">
          {t.status === "succeeded" ? (
            <>
              <h1>Paiement confirmé</h1>
              <p className="lead">{to} confirme avoir reçu vos {fcfa(t.amount_xof)}. Référence {t.reference}.</p>
              {t.scope === "contribution" ? <p><Link className="btn btn-primary" href={`/r/${t.ref}`}>Voir mon reçu</Link></p> : <p className="muted">Votre facture {t.invoice.number} est à jour : rouvrez le lien de votre devis.</p>}
            </>
          ) : t.status === "declared" ? (
            <>
              <h1>En attente de confirmation</h1>
              <p className="lead">{to} vérifie son compte Mobile Money. Gardez ce lien : la confirmation s&apos;affiche ici.</p>
              <p className="muted">{fcfa(t.amount_xof)} · référence {t.reference}{t.txn_id ? ` · transaction ${t.txn_id}` : ""}</p>
              <p><a className="btn btn-quiet" href={`/p/${t.ref}`}>Actualiser</a></p>
            </>
          ) : (
            <>
              <h1>{t.status === "disputed" ? "Paiement pas encore retrouvé" : `Envoyez ${fcfa(t.amount_xof)}`}</h1>
              <p className="lead">{t.status === "disputed" ? `${to} ne voit pas encore votre argent. Vérifiez le numéro et votre SMS, puis signalez-le à nouveau avec le numéro de transaction. Ne payez pas deux fois.` : `L'argent va directement à ${to}. eventAfrik ne le touche pas.`}</p>
              <PaySteps t={t}>
                <GuestForm action={declareTransferAction.bind(null, t.ref)} submit="J'ai envoyé l'argent"><TxnField /></GuestForm>
              </PaySteps>
              <p className="hint">N&apos;envoyez jamais votre code secret à personne.</p>
            </>
          )}
        </div>
      </main>
      <Footer />
    </ToneShell>
  );
}
