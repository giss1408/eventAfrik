import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { sandboxSettleAction } from "@/app/actions";
import { Footer } from "@/components/Footer";
import { PrintButton, ReceiptLive } from "@/components/ReceiptLive";
import { ToneShell } from "@/components/ToneShell";
import { getContribution } from "@/lib/api";
import { dayLong, fcfa, hour } from "@/lib/format";
import { copyFor, paymentState } from "@/lib/server-values";

export const metadata: Metadata = { title: "Reçu de contribution" };
type Props = { params: Promise<{ ref: string }> };

export default async function Receipt({ params }: Props) {
  const { ref } = await params;
  const c = await getContribution(ref);
  if (c.direct && c.status !== "succeeded") redirect(`/p/${c.ref}`); // paying and waiting happen on the payment page
  const tone = c.event.tone;
  const state = paymentState(c.status);
  const when = (iso: string) => `${dayLong(iso, "Africa/Abidjan")} à ${hour(iso, "Africa/Abidjan")}`;
  return (
    <ToneShell tone={tone}>
      <ReceiptLive pending={state === "pending" || state === "declared" || state === "unknown"} />
      <main className="plain">
        <div className="wrap">
          {c.status === "succeeded" && c.receipt ? (
            <article className="receipt" aria-labelledby="h-rec">
              <h1 id="h-rec">{copyFor(tone).thanks}</h1>
              <dl>
                <div><dt>Reçu n°</dt><dd>{c.receipt.number}</dd></div>
                <div><dt>Pour</dt><dd>{c.event.host_names}</dd></div>
                <div><dt>Montant</dt><dd>{fcfa(c.receipt.amount_xof)}</dd></div>
                {c.receipt.donor_name && <div><dt>Donateur</dt><dd>{c.receipt.donor_name}</dd></div>}
                <div><dt>Payé le</dt><dd>{when(c.receipt.paid_at)}</dd></div>
              </dl>
              <PrintButton />
            </article>
          ) : c.status === "pending" ? (
            <>
              <h1>En attente de confirmation</h1>
              <p className="lead">Validez le paiement sur votre téléphone. Cette page se met à jour toute seule dès que votre opérateur confirme.</p>
              <p className="muted">Montant : {fcfa(c.amount_xof)}</p>
              {process.env.SANDBOX_UI === "1" && (
                <form action={sandboxSettleAction.bind(null, ref)}>
                  <button className="btn btn-quiet">Paiement de test : confirmer</button>
                </form>
              )}
            </>
          ) : c.status === "disputed" ? (
            <>
              <h1>Montant à vérifier</h1>
              <p className="lead">Le montant confirmé par votre opérateur ne correspond pas à votre contribution. Contactez les organisateurs avec cette référence : <strong>{c.ref}</strong>.</p>
            </>
          ) : state === "failed" || state === "expired" ? (
            <>
              <h1>Le paiement n&apos;a pas abouti</h1>
              <p className="lead">Si votre compte a été débité, le reçu apparaîtra ici dès que votre opérateur le confirme. Sinon, vous pouvez recommencer depuis la page de l&apos;événement.</p>
            </>
          ) : (
            <>
              <h1>Paiement en cours de vérification</h1>
              <p className="lead">Nous attendons la réponse. Ne payez pas une deuxième fois : cette page se met à jour toute seule. Référence : <strong>{c.ref}</strong>.</p>
            </>
          )}
        </div>
      </main>
      <Footer />
    </ToneShell>
  );
}
