"use client";

import { useFormMemory } from "@/lib/use-form-memory";
import { useActionState } from "react";
import { rsvpAction, type FormState } from "@/app/actions";
import { hour, tzOf } from "@/lib/format";
import type { Invitation } from "@/lib/types";
import { copyFor, label } from "@/lib/server-values";

const LABEL = { yes: "Oui", no: "Non", maybe: "Peut-être" } as const;

export function RsvpForm({ token, invitation }: { token: string; invitation: Invitation }) {
  const { guest, event, rsvp_open } = invitation;
  const copy = copyFor(event.tone);
  const [state, action, pending] = useActionState<FormState, FormData>(rsvpAction.bind(null, token), {});
  const { ref, remember } = useFormMemory(state);
  const answered = guest.rsvp !== "pending";
  const tz = tzOf(event.country);
  const choices: [string, string][] = [["yes", copy.rsvpYes], ["no", copy.rsvpNo], ...(copy.rsvpMaybe ? [["maybe", copy.rsvpMaybe] as [string, string]] : [])];

  if (!rsvp_open) {
    return (
      <section className="section" id="repondre">
        <div className="wrap">
          <h2>{copy.rsvpTitle}</h2>
          <p>Les réponses sont closes pour cet événement.{answered && ` Votre réponse : ${label(LABEL, guest.rsvp, "enregistrée")}.`}</p>
        </div>
      </section>
    );
  }
  return (
    <section className="section" id="repondre" aria-labelledby="h-rsvp">
      <div className="wrap">
        <h2 id="h-rsvp">{copy.rsvpTitle}</h2>
        {state.ok && (
          <p className="notice notice-ok" role="status">{copy.rsvpDone} Vous pouvez la modifier jusqu&apos;à la clôture.</p>
        )}
        {!state.ok && answered && (
          <p className="notice" role="status">
            Votre réponse actuelle : <strong>{label(LABEL, guest.rsvp, "enregistrée")}</strong>
            {guest.rsvp === "yes" && guest.rsvp_party ? `, ${guest.rsvp_party} personne${guest.rsvp_party > 1 ? "s" : ""}` : ""}. Vous pouvez la changer ci-dessous.
          </p>
        )}
        <form ref={ref} action={(fd) => { remember(fd); action(fd); }} className="form" aria-describedby={state.error ? "rsvp-error" : undefined}>
          <fieldset className="choices">
            <legend>{copy.rsvpQuestion}</legend>
            {choices.map(([value, words]) => (
              <label key={value} className="choice">
                <input type="radio" name="answer" value={value} required defaultChecked={guest.rsvp === value} />
                <span>{words}</span>
              </label>
            ))}
          </fieldset>
          {guest.party_size > 1 && (
            <div className="field">
              <label htmlFor="party">Combien de personnes viendront ?</label>
              <select id="party" name="party" defaultValue={String(guest.rsvp_party || guest.party_size)}>
                {Array.from({ length: guest.party_size }, (_, i) => i + 1).map((n) => (
                  <option key={n} value={n}>{n} (vous inclus)</option>
                ))}
              </select>
              <p className="hint">Votre invitation est valable pour {guest.party_size} personnes au plus.</p>
            </div>
          )}
          {event.sessions.length > 1 && (
            <fieldset className="checks">
              <legend>Aux cérémonies suivantes</legend>
              {event.sessions.map((s) => (
                <label key={s.id} className="check">
                  <input type="checkbox" name="session" value={s.id} defaultChecked={guest.rsvp_session_ids?.includes(s.id) ?? true} />
                  <span>{s.label} <span className="muted">({hour(s.starts_at, tz)})</span></span>
                </label>
              ))}
            </fieldset>
          )}
          <div className="field">
            <label htmlFor="note">Un mot pour {event.tone === "hommage" ? "la famille" : "les organisateurs"} (facultatif)</label>
            <textarea id="note" name="note" rows={3} maxLength={300} defaultValue={guest.rsvp_note ?? ""} />
          </div>
          {state.error && <p id="rsvp-error" className="notice notice-error" role="alert">{state.error}</p>}
          <button className="btn btn-primary" disabled={pending}>{pending ? "Envoi…" : answered ? "Modifier ma réponse" : "Envoyer ma réponse"}</button>
        </form>
      </div>
    </section>
  );
}
