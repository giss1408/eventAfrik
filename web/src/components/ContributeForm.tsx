"use client";

import { useFormMemory } from "@/lib/use-form-memory";
import { useActionState, useState } from "react";
import { contributeAction, type FormState } from "@/app/actions";
import { fcfa } from "@/lib/format";
import { PROVIDER } from "@/lib/labels";
import type { PublicEvent } from "@/lib/types";
import { copyFor, label } from "@/lib/server-values";

export function ContributeForm({ event }: { event: PublicEvent }) {
  const copy = copyFor(event.tone);
  const hommage = event.tone === "hommage";
  const [state, action, pending] = useActionState<FormState, FormData>(contributeAction.bind(null, event.slug), {});
  const { ref, remember } = useFormMemory(state);
  const [amount, setAmount] = useState<string>("");
  const [anonymous, setAnonymous] = useState(hommage);
  // one key per opened form: a double tap or a retry cannot charge twice
  const [key] = useState(() => crypto.randomUUID());
  const n = Number(amount.replace(/\s/g, ""));
  const valid = Number.isInteger(n) && n > 0;
  const direct = !!event.payment_options?.direct;
  const operators = event.payment_options?.operators ?? [];

  return (
    <section className="section" id="don" aria-labelledby="h-don">
      <div className="wrap">
        <h2 id="h-don">{copy.giveTitle}</h2>
        <p className="lead">{copy.giveHint}</p>
        <form ref={ref} action={(fd) => { remember(fd); action(fd); }} className="form" aria-describedby={state.error ? "don-error" : undefined}>
          <input type="hidden" name="key" value={key} />
          <fieldset className="amounts">
            <legend>Montant</legend>
            {copy.amounts.map((a) => (
              <label key={a} className="chip">
                <input type="radio" name="preset" value={a} checked={n === a} onChange={() => setAmount(String(a))} />
                <span>{fcfa(a)}</span>
              </label>
            ))}
          </fieldset>
          <div className="field">
            <label htmlFor="amount">Autre montant (FCFA)</label>
            <input id="amount" name="amount" inputMode="numeric" autoComplete="off" required value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^\d\s]/g, ""))} placeholder="par exemple 15 000" />
          </div>
          <label className="check">
            <input type="checkbox" name="anonymous" checked={anonymous} onChange={(e) => setAnonymous(e.target.checked)} />
            <span>{hommage ? "Don anonyme" : "Je préfère rester anonyme"}</span>
          </label>
          {!anonymous && (
            <>
              <div className="field">
                <label htmlFor="name">Votre nom</label>
                <input id="name" name="name" autoComplete="name" maxLength={80} />
              </div>
              {!hommage && (
                <label className="check">
                  <input type="checkbox" name="show_amount" />
                  <span>Afficher mon montant dans la liste</span>
                </label>
              )}
            </>
          )}
          {direct && operators.length > 1 && (
            <fieldset className="amounts">
              <legend>Payer avec</legend>
              {operators.map((o) => (
                <label key={o} className="chip"><input type="radio" name="operator" value={o} required /><span>{label(PROVIDER, o)}</span></label>
              ))}
            </fieldset>
          )}
          {direct && operators.length === 1 && <input type="hidden" name="operator" value={operators[0]} />}
          <div className="field">
            <label htmlFor="phone">Votre numéro Mobile Money</label>
            <input id="phone" name="phone" type="tel" inputMode="tel" autoComplete="tel" placeholder="07 01 02 03 04" required={direct} />
            <p className="hint">{direct ? "La famille s'en sert pour retrouver votre paiement et vous remercier. Il n'apparaît jamais sur la page publique." : "Pour valider le paiement sur votre téléphone. Il n'est pas affiché."}</p>
          </div>
          <div className="field">
            <label htmlFor="message">{hommage ? "Un message de condoléances (facultatif)" : "Un message (facultatif)"}</label>
            <textarea id="message" name="message" rows={3} maxLength={500} />
            {hommage && <p className="hint">La famille lit votre message avant qu&apos;il apparaisse dans le livre d&apos;or.</p>}
          </div>
          {state.error && <p id="don-error" className="notice notice-error" role="alert">{state.error}</p>}
          <button className="btn btn-primary" disabled={pending || !valid}>{pending ? "Un instant…" : valid ? `${copy.giveCta} · ${fcfa(n)}` : copy.giveCta}</button>
        </form>
      </div>
    </section>
  );
}
