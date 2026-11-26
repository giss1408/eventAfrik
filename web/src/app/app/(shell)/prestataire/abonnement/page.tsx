import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { declareFeeAction, startFeeAction } from "@/app/app/direct-actions";
import { FeePanel } from "@/components/direct/FeePanel";
import type { FeeState } from "@/lib/direct";
import { dateLong, fcfa } from "@/lib/format";
import { getMyVendor, orgPage } from "@/lib/org";

export const metadata: Metadata = { title: "Abonnement" };

export default async function Subscription() {
  if (!(await getMyVendor())) redirect("/app/prestataire");
  const s = await orgPage<FeeState>("/v1/fees/vendor");
  const open = s.fee && s.fee.status !== "succeeded";
  return (
    <>
      <section className="panel">
        <h2>Mon abonnement</h2>
        {!s.amount_xof ? <p className="muted">L&apos;abonnement est gratuit pour le moment.</p> : (
          <p className={s.due ? "msg msg-info" : "msg msg-ok"}>
            {fcfa(s.amount_xof)} pour 30 jours. {s.paid_until ? `${s.due ? "Terminé depuis le" : "Payé jusqu'au"} ${dateLong(s.paid_until.slice(0, 10))}.` : "Pas encore activé."}{s.due ? " Il est nécessaire pour envoyer des devis." : ""}
          </p>
        )}
      </section>
      {s.amount_xof > 0 && (s.due || open) && <FeePanel title="Payer 30 jours" state={s} start={startFeeAction.bind(null, { vendor: true })} declare={(ref) => declareFeeAction.bind(null, ref)} />}
      {s.amount_xof > 0 && !s.due && !open && (
        <details className="more">
          <summary>Payer le mois suivant à l&apos;avance</summary>
          <FeePanel title="Prolonger de 30 jours" state={s} start={startFeeAction.bind(null, { vendor: true })} declare={(ref) => declareFeeAction.bind(null, ref)} />
        </details>
      )}
    </>
  );
}
