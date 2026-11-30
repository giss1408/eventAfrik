import type { ReactNode } from "react";
import { CopyButton } from "@/components/org/CopyButton";
import { type Instructions, localNumber, telHref } from "@/lib/direct";
import { fcfa } from "@/lib/format";
import { PROVIDER } from "@/lib/labels";
import { label } from "@/lib/server-values";

/** Everything the payer needs on one screen: how much, to which number, under which name, with which reference. */
export function PaySteps({ t, children }: { t: Instructions; children?: ReactNode }) {
  const number = localNumber(t.to.number);
  return (
    <ol className="paysteps">
      <li>
        <p>Dans votre application <strong>{label(PROVIDER, t.operator)}</strong>, envoyez <strong>{fcfa(t.amount_xof)}</strong> au numéro :</p>
        <p className="paybig">{number}</p>
        <p>Vérifiez que le nom affiché est <strong>{t.to.holder}</strong>.</p>
        <div className="payactions">
          <CopyButton text={number.replace(/\s/g, "")} label="Copier le numéro" />
          <CopyButton text={String(t.amount_xof)} label="Copier le montant" />
          {t.dial && <a className="btn btn-quiet btn-sm" href={telHref(t.dial)}>Ouvrir le menu {t.dial}</a>}
        </div>
      </li>
      <li>
        <p>Référence : <strong>{t.reference}</strong>. Ajoutez-la en motif si votre application le propose.</p>
        <div className="payactions"><CopyButton text={t.reference} label="Copier la référence" /></div>
      </li>
      <li>
        <p>Revenez ici et confirmez que vous avez envoyé l&apos;argent.</p>
        {children}
      </li>
    </ol>
  );
}

export function TxnField() {
  return (
    <div className="field">
      <label htmlFor="txn">Numéro de transaction reçu par SMS (facultatif)</label>
      <input id="txn" name="txn" maxLength={40} autoComplete="off" pattern="[A-Za-z0-9 ._\/\-]*" />
      <p className="hint">Il aide le bénéficiaire à retrouver votre paiement.</p>
    </div>
  );
}
