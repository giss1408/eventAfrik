"use client";

import { useActionState, useState } from "react";
import type { FormState } from "@/lib/form-state";
import { useFormMemory } from "@/lib/use-form-memory";
import type { Kind, OrgEvent } from "@/lib/org-types";
import { MusicPicker } from "./MusicPicker";
import { TemplatePicker } from "./TemplatePicker";

const JOYFUL: [Kind, string, string][] = [
  ["wedding", "Mariage", "Planifiez, budgétisez et invitez vos proches"],
  ["baptism", "Baptême ou communion", "Une cérémonie plus intime"],
  ["ceremony", "Autre cérémonie", "Anniversaire, remise de diplôme, fiançailles…"],
  ["corporate", "Événement d'entreprise", "Séminaire, lancement, soirée d'équipe"],
];
const HOST: Record<Kind, [string, string]> = {
  wedding: ["Les mariés", "Awa & Yao"],
  baptism: ["Le baptisé ou la famille", "Petit Jean Koné"],
  ceremony: ["Les organisateurs", "Famille Traoré"],
  corporate: ["L'entreprise", "Société Soleil SARL"],
  funeral: ["Nom de la personne défunte", "Papa Ibrahim Koné"],
};

export function EventForm({ action, event }: { action: (prev: FormState, form: FormData) => Promise<FormState>; event?: OrgEvent }) {
  const [state, run, pending] = useActionState<FormState, FormData>(action, {});
  const { ref, remember } = useFormMemory(state);
  const [kind, setKind] = useState<Kind | "">(event?.kind ?? "");
  const [cagnotte, setCagnotte] = useState(event?.cagnotte_enabled ?? true);
  const funeral = kind === "funeral";
  const [hostLabel, hostPh] = kind ? HOST[kind] : ["Noms", ""];
  const editing = !!event;

  return (
    <form ref={ref} action={(fd) => { remember(fd); run(fd); }} className="stack stack-lg">
      {!editing && (
        <>
          <fieldset className="kinds">
            <legend>Quel événement organisez-vous ?</legend>
            {JOYFUL.map(([v, label, hint]) => (
              <label key={v} className="kind">
                <input type="radio" name="kind" value={v} checked={kind === v} onChange={() => setKind(v)} required />
                <span><strong>{label}</strong><small>{hint}</small></span>
              </label>
            ))}
            <label className="kind kind-hommage">
              <input type="radio" name="kind" value="funeral" checked={kind === "funeral"} onChange={() => setKind("funeral")} required />
              <span><strong>Funérailles ou hommage</strong><small>Soutenez la famille, gérez l&apos;urgence et l&apos;organisation</small></span>
            </label>
          </fieldset>
        </>
      )}
      {editing && <input type="hidden" name="kind" value={event.kind} />}
      {(kind || editing) && (
        <>
          <div className="field">
            <label htmlFor="title">Titre</label>
            <input id="title" name="title" required minLength={3} maxLength={120} defaultValue={event?.title} placeholder={funeral ? "Hommage à Papa Koné" : "Mariage de Awa et Yao"} />
            <p className="hint">C&apos;est le titre que verront vos invités.</p>
          </div>
          <div className="field">
            <label htmlFor="host_names">{hostLabel}</label>
            <input id="host_names" name="host_names" required minLength={2} maxLength={160} defaultValue={event?.host_names} placeholder={hostPh} />
          </div>
          <div className="row">
            <div className="field">
              <label htmlFor="starts_on">{funeral ? "Date des obsèques" : "Date de l'événement"}</label>
              <input id="starts_on" type="date" name="starts_on" defaultValue={event?.starts_on ?? ""} />
            </div>
            {funeral && (
              <div className="field">
                <label htmlFor="death_date">Date du décès</label>
                <input id="death_date" type="date" name="death_date" defaultValue={event?.death_date ?? ""} />
              </div>
            )}
          </div>
          <div className="row">
            <div className="field">
              <label htmlFor="city">Ville</label>
              <input id="city" name="city" maxLength={80} defaultValue={event?.city ?? ""} placeholder="Abidjan" />
            </div>
            {!editing && (
              <div className="field">
                <label htmlFor="country">Pays</label>
                <select id="country" name="country" defaultValue="CI">
                  <option value="CI">Côte d&apos;Ivoire</option>
                  <option value="CM">Cameroun</option>
                  <option value="SN">Sénégal</option>
                </select>
              </div>
            )}
          </div>
          <TemplatePicker key={funeral ? "h" : "j"} tone={funeral ? "hommage" : "joyful"} current={event?.card_template} previewHref={event ? (k) => `/app/evenements/${event.id}/apercu?t=${k}` : undefined} />
          <MusicPicker key={funeral ? "mh" : "mj"} tone={funeral ? "hommage" : "joyful"} current={event?.music} />
          <div className="field">
            <label htmlFor="description">{funeral ? "Un mot de la famille (facultatif)" : "Un mot pour vos invités (facultatif)"}</label>
            <textarea id="description" name="description" rows={3} maxLength={2000} defaultValue={event?.description ?? ""} />
          </div>
          <fieldset className="stack">
            <legend>{funeral ? "Dons de condoléances" : "Cagnotte"}</legend>
            <label className="check">
              <input type="checkbox" name="cagnotte_enabled" checked={cagnotte} onChange={(e) => setCagnotte(e.target.checked)} />
              <span>{funeral ? "Recevoir des dons par Mobile Money" : "Permettre à vos invités de contribuer par Mobile Money"}</span>
            </label>
            {cagnotte && !funeral && (
              <div className="field">
                <label htmlFor="goal">Objectif (FCFA, facultatif)</label>
                <input id="goal" name="goal" inputMode="numeric" defaultValue={event?.cagnotte_goal_xof ?? ""} placeholder="2 000 000" />
              </div>
            )}
            {cagnotte && (
              <label className="check">
                <input type="checkbox" name="show_total_public" defaultChecked={event?.show_total_public ?? true} />
                <span>Afficher le total collecté sur la page publique</span>
              </label>
            )}
            {funeral && cagnotte && <p className="hint">Aucune commission n&apos;est prélevée sur les dons de condoléances. Les retraits demandent la signature du chef de famille et du trésorier.</p>}
          </fieldset>
        </>
      )}
      {state.error && <p className="msg msg-error" role="alert">{state.error}</p>}
      {state.ok && state.notice && <p className="msg msg-ok" role="status">{state.notice}</p>}
      {(kind || editing) && <button className="btn btn-primary" disabled={pending}>{pending ? "Un instant…" : editing ? "Enregistrer" : "Créer l'événement"}</button>}
    </form>
  );
}
