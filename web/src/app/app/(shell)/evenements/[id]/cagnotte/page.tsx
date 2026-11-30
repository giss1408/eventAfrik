import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cancelWithdrawalAction, moderateAction, requestWithdrawalAction, signWithdrawalAction } from "@/app/app/actions";
import { addWalletAction, approveWalletAction, decideTransferAction, removeWalletAction } from "@/app/app/direct-actions";
import { Incoming } from "@/components/direct/Incoming";
import { Wallets } from "@/components/direct/Wallets";
import { ActionForm } from "@/components/org/ActionForm";
import { Chip, Empty, Tile } from "@/components/org/ui";
import { fcfa } from "@/lib/format";
import { PAY_STATUS, PROVIDER, ROLE, WD_STATUS } from "@/lib/labels";
import { CAN, getEvent, orgPage, parseId } from "@/lib/org";
import type { IncomingTransfer, Wallet } from "@/lib/direct";
import type { Balance, ContributionRow, WithdrawalRow } from "@/lib/org-types";
import { label, statusOf } from "@/lib/server-values";

export const metadata: Metadata = { title: "Cagnotte" };

const PasswordField = ({ id }: { id: string }) => (
  <div className="field">
    <label htmlFor={id}>Votre mot de passe</label>
    <input id={id} name="password" type="password" autoComplete="current-password" required />
    <p className="hint">Pour votre sécurité, l&apos;argent ne bouge qu&apos;après confirmation de votre mot de passe.</p>
  </div>
);

export default async function Cagnotte({ params }: { params: Promise<{ id: string }> }) {
  const id = parseId((await params).id);
  const e = await getEvent(id);
  if (!CAN.money(e.my_role) || !e.cagnotte_enabled) notFound();
  const [b, c, w] = await Promise.all([
    orgPage<Balance>(`/v1/events/${id}/cagnotte`),
    orgPage<{ items: ContributionRow[] }>(`/v1/events/${id}/contributions?limit=100`),
    orgPage<WithdrawalRow[]>(`/v1/events/${id}/withdrawals`),
  ]);
  const inbox = (status: string) => orgPage<{ items: IncomingTransfer[] }>(`/v1/events/${id}/transfers?status=${status}`).then((r) => r.items);
  const direct = b.direct ? await Promise.all([orgPage<Wallet[]>(`/v1/events/${id}/wallets`), inbox("declared"), inbox("succeeded")]) : null;
  // withdrawals only exist for money the platform holds (aggregator payments made before, or in the other mode)
  const holds = !b.direct || b.gross_xof - b.direct_xof > 0 || w.length > 0;
  const hommage = e.tone === "hommage";
  const me = e.my_role!;
  const base = `/app/evenements/${id}`;
  const signers = b.signers_required.map((r) => label(ROLE, r)).join(" et ");
  const pendingMsgs = c.items.filter((x) => x.message_status === "pending").length;
  return (
    <>
      <section>
        <div className="tiles">
          <Tile label={hommage ? "Dons reçus" : "Total collecté"} value={fcfa(b.gross_xof)} hint={`${b.contributions} contribution${b.contributions > 1 ? "s" : ""}`} />
          {b.direct && <Tile label="Reçu sur votre numéro" value={fcfa(b.direct_xof)} hint="Confirmé par vous, sans commission" />}
          {b.fees_xof > 0 && <Tile label="Commission eventAfrik" value={fcfa(b.fees_xof)} hint="2,5 % de chaque contribution" />}
          {holds && <><Tile label="Déjà retiré" value={fcfa(b.withdrawn_xof)} hint={b.pending_withdrawals_xof ? `${fcfa(b.pending_withdrawals_xof)} en cours` : undefined} />
          <Tile label="Disponible" value={fcfa(b.available_xof)} hint={b.goal_xof ? `Objectif ${fcfa(b.goal_xof)}` : undefined} /></>}
        </div>
      </section>

      {direct && (
        <>
          <Incoming waiting={direct[1]} confirmed={direct[2]} decide={(ref, what) => decideTransferAction.bind(null, { event: id }, ref, what)} />
          <Wallets wallets={direct[0]} canManage={b.can_request} add={addWalletAction.bind(null, { event: id })} remove={(w) => removeWalletAction.bind(null, { event: id }, w)} approve={(w) => approveWalletAction.bind(null, id, w)}
            note={b.signers_required.length > 1 ? `Les donateurs envoient l'argent directement sur ce numéro. Il doit être validé par ${signers}.` : "Vos invités envoient l'argent directement sur ce numéro, et vous confirmez ce que vous recevez."} />
        </>
      )}

      {holds && <section className="panel">
        <div className="sectionhead">
          <h2>Retraits</h2>
        </div>
        <p className="muted">{hommage ? `Chaque retrait demande la signature de ${signers}.` : "Vous demandez un retrait ; l'équipe eventAfrik envoie l'argent sur votre numéro Mobile Money."} Votre mot de passe est demandé à chaque étape.</p>
        {!w.length ? (
          <Empty title="Aucun retrait pour l'instant" />
        ) : (
          <ul className="wdlist">
            {w.map((x) => {
              const [words, cls] = statusOf(WD_STATUS, x.status);
              const iSigned = x.signed_by_roles.includes(me);
              const mustSign = x.status === "requested" && x.waiting_for_roles.includes(me);
              return (
                <li key={x.id} className="wd">
                  <div className="wd-top">
                    <strong>{fcfa(x.amount_xof)}</strong>
                    <Chip label={words} cls={cls} />
                  </div>
                  <p className="muted">{label(PROVIDER, x.provider)} {x.wallet}{x.reason ? ` · ${x.reason}` : ""}</p>
                  {x.status === "requested" && (
                    <p className="muted">Signé par : {x.signed_by_roles.map((r) => label(ROLE, r)).join(", ") || "personne"}. En attente de : {x.waiting_for_roles.map((r) => label(ROLE, r)).join(", ")}.</p>
                  )}
                  {mustSign && (
                    <details className="more" open>
                      <summary>Votre signature est attendue</summary>
                      <ActionForm action={signWithdrawalAction.bind(null, id, x.id, "approve")} submit="Approuver ce retrait"><PasswordField id={`ap-${x.id}`} /></ActionForm>
                      <ActionForm action={signWithdrawalAction.bind(null, id, x.id, "reject")} submit="Refuser" variant="danger"><PasswordField id={`rj-${x.id}`} /></ActionForm>
                    </details>
                  )}
                  {x.status === "requested" && iSigned && !mustSign && (
                    <ActionForm bare action={cancelWithdrawalAction.bind(null, id, x.id)} submit="Annuler ma demande" variant="quiet" />
                  )}
                </li>
              );
            })}
          </ul>
        )}
        {b.can_request ? (
          <details className="more">
            <summary>Demander un retrait</summary>
            <ActionForm action={requestWithdrawalAction.bind(null, id)} submit="Envoyer la demande" reset>
              <p className="hint">Disponible : {fcfa(b.available_xof)}.</p>
              <div className="row">
                <div className="field">
                  <label htmlFor="wd-amount">Montant (FCFA)</label>
                  <input id="wd-amount" name="amount" inputMode="numeric" required placeholder="50 000" />
                </div>
                <div className="field">
                  <label htmlFor="wd-provider">Opérateur</label>
                  <select id="wd-provider" name="provider" required defaultValue="">
                    <option value="" disabled>Choisir</option>
                    {Object.entries(PROVIDER).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                </div>
              </div>
              <div className="field">
                <label htmlFor="wd-wallet">Numéro qui reçoit l&apos;argent</label>
                <input id="wd-wallet" name="wallet" type="tel" inputMode="tel" required placeholder="07 01 02 03 04" />
              </div>
              <div className="field">
                <label htmlFor="wd-reason">À quoi servira cet argent ? (facultatif)</label>
                <input id="wd-reason" name="reason" maxLength={200} placeholder="Acompte traiteur" />
              </div>
              <PasswordField id="wd-password" />
            </ActionForm>
          </details>
        ) : (
          <p className="hint">{hommage ? `Les retraits sont demandés par ${b.signers_required.length > 1 ? "le chef de famille ou le trésorier" : label(ROLE, b.signers_required[0]!)}.` : "Seul l'organisateur principal peut demander un retrait."}</p>
        )}
      </section>}

      <section className="panel">
        <div className="sectionhead">
          <h2>{hommage ? "Dons" : "Contributions"}</h2>
          {b.contributions > 0 && <a className="btn btn-quiet btn-sm" href={`${base}/cagnotte.csv`}>Exporter pour Excel</a>}
        </div>
        {pendingMsgs > 0 && <p className="msg msg-info">{pendingMsgs} message{pendingMsgs > 1 ? "s" : ""} attend{pendingMsgs > 1 ? "ent" : ""} votre accord avant d&apos;apparaître dans le livre d&apos;or.</p>}
        {!c.items.length ? (
          <Empty title="Aucune contribution pour l'instant">
            <p>Elles apparaissent ici dès que vos invités paient depuis leur lien.</p>
          </Empty>
        ) : (
          <table className="table">
            <thead><tr><th>Donateur</th><th>Montant</th><th>Statut</th><th>Message</th></tr></thead>
            <tbody>
              {c.items.map((x) => {
                const [l, cls] = statusOf(PAY_STATUS, x.status);
                return (
                  <tr key={x.id}>
                    <td data-label="Donateur"><div><strong>{x.anonymous || !x.donor_name ? "Anonyme" : x.donor_name}</strong><span className="muted block">{new Date(x.created_at).toLocaleDateString("fr-FR")}{x.donor_phone ? ` · ${x.donor_phone}` : ""}</span></div></td>
                    <td data-label="Montant"><div>{fcfa(x.amount_xof)}{x.status === "succeeded" && x.fee_xof > 0 ? <span className="muted block">net {fcfa(x.net_xof)}</span> : null}</div></td>
                    <td data-label="Statut"><Chip label={l} cls={cls} /></td>
                    <td data-label="Message">
                      {x.message ? (
                        <div>
                          <span className="block note">« {x.message} »</span>
                          {CAN.edit(me) && x.status === "succeeded" && (
                            x.message_status === "approved" ? (
                              <ActionForm bare action={moderateAction.bind(null, id, x.id, false)} submit="Retirer du livre d'or" variant="quiet" />
                            ) : (
                              <ActionForm bare action={moderateAction.bind(null, id, x.id, true)} submit={x.message_status === "hidden" ? "Afficher" : "Approuver et afficher"} variant="quiet" />
                            )
                          )}
                          {x.message_status === "hidden" && <span className="muted block">Masqué</span>}
                        </div>
                      ) : <span className="muted">—</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
