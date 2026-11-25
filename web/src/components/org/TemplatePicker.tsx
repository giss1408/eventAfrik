"use client";

import { useState } from "react";
import { templatesFor } from "@/lib/templates";
import type { Tone } from "@/lib/types";

/** Choose the card. Only the templates of this event's tone are offered: a funeral never sees a wedding card. */
export function TemplatePicker({ tone, current, previewHref }: { tone: Tone; current?: string; previewHref?: (key: string) => string }) {
  const list = templatesFor(tone);
  const [sel, setSel] = useState(current && list.some((t) => t.key === current) ? current : list[0]!.key);
  return (
    <fieldset className="tplpick">
      <legend>Le modèle de votre {tone === "hommage" ? "annonce" : "invitation"}</legend>
      <div className="tplgrid">
        {list.map((t) => (
          <label key={t.key} className="tpl">
            <input type="radio" name="card_template" value={t.key} checked={sel === t.key} onChange={() => setSel(t.key)} />
            <span className="tpl-card">
              <span className="tpl-swatch" aria-hidden="true">{t.swatch.map((c) => <i key={c} style={{ background: c }} />)}</span>
              <strong>{t.label}</strong>
              <small>{t.blurb}</small>
            </span>
          </label>
        ))}
      </div>
      {previewHref && <p className="hint"><a href={previewHref(sel)} target="_blank" rel="noopener noreferrer">Voir un aperçu du modèle « {list.find((t) => t.key === sel)?.label} »</a>. Vos invités verront l&apos;animation d&apos;ouverture, puis la page.</p>}
    </fieldset>
  );
}
