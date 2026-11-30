import type { Metadata } from "next";
import { addPlatformWalletAction, decideFeeAction, removePlatformWalletAction, savePricesAction, teamLogoutAction, teamUnlockAction } from "@/app/equipe/actions";
import { Wallets } from "@/components/direct/Wallets";
import { ActionForm } from "@/components/org/ActionForm";
import { Chip, Empty } from "@/components/org/ui";
import { unlockedSeconds } from "@/lib/areas";
import { type TeamFee, type TeamPrices, type Wallet, localNumber } from "@/lib/direct";
import { fcfa } from "@/lib/format";
import { PROVIDER } from "@/lib/labels";
import { requireTeam, teamGet } from "@/lib/team";
import { label } from "@/lib/server-values";

export const metadata: Metadata = { title: "Prix et paiements" };

const WHAT = { event: "Publication d'un événement", vendor_month: "Abonnement prestataire (30 jours)" } as const;
const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Africa/Abidjan" }) : "");

export default async function Team() {
  const { token } = await requireTeam();
  const [prices, wallets, waiting, done] = await Promise.all([
    teamGet<TeamPrices>("/v1/admin/prices"),
    teamGet<Wallet[]>("/v1/admin/wallets"),
    teamGet<TeamFee[]>("/v1/admin/fees?status=declared"),
    teamGet<TeamFee[]>("/v1/admin/fees?status=succeeded&limit=10"),
  ]);
  const left = unlockedSeconds(token, Math.floor(Date.now() / 1000));
  const seen = [...waiting, ...done].map((f) => f.txn_id?.toLowerCase()).filter(Boolean);
  const reused = (f: TeamFee) => !!f.txn_id && seen.filter((t) => t === f.txn_id!.toLowerCase()).length > 1;

  return (
    <>
      <header className="topbar">
        <div className="topbar-in">
          <span className="wordmark">eventAfrik · Équipe</span>
          <form action={teamLogoutAction}><button className="btn btn-ghost btn-sm">Se déconnecter</button></form>
        </div>
        <span className="band-mini band-full" aria-hidden="true" />
      </header>
      <main className="page">
        <div className="pagehead"><h1>Prix et paiements</h1></div>

        {left > 0 ? (
          <p className="msg msg-ok" role="status">Modifications ouvertes encore {Math.ceil(left / 60)} min.</p>
        ) : (
          <section className="panel">
            <h2>Confirmez votre identité pour modifier</h2>
            <p className="muted">Valable 5 minutes. Un code ne sert qu&apos;une fois : s&apos;il vient de servir, attendez le suivant.</p>
            <ActionForm action={teamUnlockAction} submit="Déverrouiller" reset>
              <div className="row">
                <div className="field"><label htmlFor="u-password">Mot de passe</label><input id="u-password" name="password" type="password" autoComplete="current-password" required /></div>
                <div className="field"><label htmlFor="u-code">Code à 6 chiffres</label><input id="u-code" name="code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required /></div>
              </div>
            </ActionForm>
          </section>
        )}

        <section className="panel">
          <h2>{waiting.length ? `${waiting.length} paiement${waiting.length > 1 ? "s" : ""} à confirmer` : "Paiements à confirmer"}</h2>
          {!waiting.length ? <Empty title="Rien à confirmer" /> : (
            <>
              <p className="msg msg-info">Ouvrez notre compte Mobile Money et vérifiez que l&apos;argent est arrivé <strong>avant</strong> de confirmer.</p>
              <ul className="wdlist">
                {waiting.map((f) => (
                  <li key={f.ref} className="wd">
                    <div className="wd-top"><strong>{fcfa(f.amount_xof)} · {f.subject}</strong><Chip label="En attente" cls="chip-draft" /></div>
                    <p className="muted">{label(WHAT, f.kind)} · {label(PROVIDER, f.operator)} vers {localNumber(f.to_number)} · depuis {localNumber(f.from_phone)} · {when(f.declared_at)}</p>
                    <p className="muted">Référence {f.reference}{f.txn_id ? ` · transaction ${f.txn_id}` : ""}</p>
                    {reused(f) && <p className="msg msg-error">Ce numéro de transaction apparaît sur plusieurs paiements.</p>}
                    <div className="actions">
                      <ActionForm bare action={decideFeeAction.bind(null, f.ref, "confirm")} submit="Reçu sur notre compte" />
                      <ActionForm bare action={decideFeeAction.bind(null, f.ref, "not-received")} submit="Introuvable" variant="quiet" />
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <section className="panel">
          <h2>Nos prix</h2>
          {!prices.charged && <p className="msg msg-error">Le mode de paiement actuel n&apos;est pas « direct » : ces prix ne sont pas appliqués.</p>}
          <p className="muted">En FCFA. 0 = gratuit. Les hommages sont toujours gratuits. Un nouveau prix s&apos;applique aux paiements pas encore envoyés.{prices.updated_at ? ` Dernière modification : ${when(prices.updated_at)}.` : ""}</p>
          <ActionForm action={savePricesAction} submit="Enregistrer les prix">
            <div className="row">
              <div className="field"><label htmlFor="p-event">Publication d&apos;un événement (une fois)</label><input id="p-event" name="event" inputMode="numeric" required defaultValue={prices.event_fee_xof} /></div>
              <div className="field"><label htmlFor="p-vendor">Abonnement prestataire (30 jours)</label><input id="p-vendor" name="vendor" inputMode="numeric" required defaultValue={prices.vendor_monthly_fee_xof} /></div>
            </div>
          </ActionForm>
        </section>

        <Wallets wallets={wallets} canManage add={addPlatformWalletAction} remove={(id) => removePlatformWalletAction.bind(null, id)} proof={() => null}
          note="Les familles et les prestataires nous paient directement sur ces numéros. Sans numéro, personne ne peut payer : fixez un prix seulement après en avoir enregistré un." />

        {done.length > 0 && (
          <section className="panel">
            <h2>Derniers paiements confirmés</h2>
            <ul className="wdlist">
              {done.map((f) => (
                <li key={f.ref} className="wd">
                  <div className="wd-top"><strong>{fcfa(f.amount_xof)} · {f.subject}</strong><Chip label="Reçu" cls="chip-ok" /></div>
                  <p className="muted">{label(WHAT, f.kind)} · {f.reference} · {when(f.completed_at)}</p>
                  {f.thank_you && <div className="actions"><a className="btn btn-wa" href={f.thank_you.whatsapp_link} target="_blank" rel="noopener noreferrer">Remercier sur WhatsApp</a></div>}
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </>
  );
}
