import { PaySteps, TxnField } from "@/components/direct/PaySteps";
import { ActionForm } from "@/components/org/ActionForm";
import type { FeeState } from "@/lib/direct";
import type { FormState } from "@/lib/form-state";
import { fcfa } from "@/lib/format";
import { PROVIDER } from "@/lib/labels";

type Action = (prev: FormState, form: FormData) => Promise<FormState>;

/** Paying eventAfrik the same way: our number, the amount, a reference; confirmed when the team sees the money. */
export function FeePanel({ title, state, start, declare }: { title: string; state: FeeState; start: Action; declare: (ref: string) => Action }) {
  const f = state.fee && state.fee.status !== "succeeded" ? state.fee : null;
  const choose = (
    <ActionForm action={start} submit={f ? "Changer d'opérateur" : `Payer ${fcfa(state.amount_xof)}`} variant={f ? "quiet" : "primary"}>
      {state.operators.length > 1 && (
        <div className="field">
          <label htmlFor="fee-operator">Payer avec</label>
          <select id="fee-operator" name="operator" required defaultValue={f?.operator ?? ""}>
            <option value="" disabled>Choisir</option>
            {state.operators.map((o) => <option key={o} value={o}>{PROVIDER[o]}</option>)}
          </select>
        </div>
      )}
    </ActionForm>
  );
  return (
    <section className="panel">
      <h2>{title}</h2>
      {!f ? (
        state.operators.length ? choose : <p className="msg msg-info">Le paiement n&apos;est pas encore ouvert. Contactez l&apos;équipe eventAfrik.</p>
      ) : f.status === "declared" ? (
        <p className="msg msg-info" role="status">Paiement de {fcfa(f.amount_xof)} signalé (réf. {f.reference}). Il est confirmé dès que l&apos;équipe eventAfrik le voit sur son compte.</p>
      ) : (
        <>
          {f.status === "disputed" && <p className="msg msg-error" role="alert">Nous ne trouvons pas encore votre paiement. Vérifiez votre compte, puis signalez-le à nouveau avec le numéro de transaction.</p>}
          <PaySteps t={f}>
            <ActionForm action={declare(f.ref)} submit="J'ai envoyé l'argent"><TxnField /></ActionForm>
          </PaySteps>
          {f.status === "pending" && state.operators.length > 1 && <details className="more"><summary>Payer avec un autre opérateur</summary>{choose}</details>}
        </>
      )}
    </section>
  );
}
