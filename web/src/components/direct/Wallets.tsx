import type { ReactNode } from "react";
import { ActionForm } from "@/components/org/ActionForm";
import { Chip } from "@/components/org/ui";
import { type Wallet, localNumber } from "@/lib/direct";
import type { FormState } from "@/lib/form-state";
import { PROVIDER } from "@/lib/labels";
import { label, statusOf } from "@/lib/server-values";

const WALLET_STATUS: Record<string, [string, string]> = { active: ["Actif", "chip-ok"], proposed: ["Deuxième signature attendue", "chip-draft"] };

type Action = (prev: FormState, form: FormData) => Promise<FormState>;

const Password = ({ id }: { id: string }) => (
  <div className="field">
    <label htmlFor={id}>Votre mot de passe</label>
    <input id={id} name="password" type="password" autoComplete="current-password" required />
  </div>
);

/** The number that receives the money. Changing it always asks for the password again. */
export function Wallets({ wallets, canManage, add, remove, approve, note, proof = (id: string) => <Password id={id} /> }: {
  wallets: Wallet[];
  canManage: boolean;
  add: Action;
  remove: (id: number) => Action;
  approve?: (id: number) => Action;
  note: string;
  /** What proves identity inside each form: the password by default; nothing where the page unlocks changes as a whole. */
  proof?: (id: string) => ReactNode;
}) {
  return (
    <section className="panel">
      <h2>Numéro qui reçoit l&apos;argent</h2>
      <p className="muted">{note}</p>
      {!wallets.length && <p className="msg msg-info">Aucun numéro enregistré : personne ne peut encore payer.</p>}
      <ul className="wdlist">
        {wallets.map((w) => (
          <li key={w.id} className="wd">
            <div className="wd-top">
              <strong>{label(PROVIDER, w.operator)} · {localNumber(w.number)}</strong>
              <Chip label={statusOf(WALLET_STATUS, w.status)[0]} cls={statusOf(WALLET_STATUS, w.status)[1]} />
            </div>
            <p className="muted">Au nom de {w.holder_name}{w.member_name ? ` · confirmé par ${w.member_name}` : ""}</p>
            {w.can_approve && approve && (
              <details className="more" open>
                <summary>Votre signature est attendue : vérifiez le numéro et le nom</summary>
                <ActionForm action={approve(w.id)} submit="Valider ce numéro">{proof(`ok-${w.id}`)}</ActionForm>
              </details>
            )}
            {canManage && (
              <details className="more">
                <summary>Retirer ce numéro</summary>
                <ActionForm action={remove(w.id)} submit="Retirer" variant="danger">{proof(`rm-${w.id}`)}</ActionForm>
              </details>
            )}
          </li>
        ))}
      </ul>
      {canManage && (
        <details className="more" open={!wallets.length}>
          <summary>{wallets.length ? "Ajouter ou changer un numéro" : "Enregistrer mon numéro"}</summary>
          <ActionForm action={add} submit="Enregistrer le numéro" reset>
            <div className="row">
              <div className="field">
                <label htmlFor="w-operator">Opérateur</label>
                <select id="w-operator" name="operator" required defaultValue="">
                  <option value="" disabled>Choisir</option>
                  {Object.entries(PROVIDER).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </div>
              <div className="field">
                <label htmlFor="w-number">Votre numéro Mobile Money</label>
                <input id="w-number" name="number" type="tel" inputMode="tel" required placeholder="07 01 02 03 04" />
              </div>
            </div>
            <div className="field">
              <label htmlFor="w-holder">Nom affiché par l&apos;opérateur</label>
              <input id="w-holder" name="holder" required minLength={2} maxLength={80} />
              <p className="hint">Le payeur le compare avant d&apos;envoyer.</p>
            </div>
            {proof("w-password")}
          </ActionForm>
        </details>
      )}
    </section>
  );
}
