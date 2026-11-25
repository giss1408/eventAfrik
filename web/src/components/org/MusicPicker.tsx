"use client";

import { useState } from "react";
import { tracksFor } from "@/lib/music";
import type { Tone } from "@/lib/types";

/** Silence by default. Listen to a loop before choosing it: the sample loads only when asked for. */
export function MusicPicker({ tone, current }: { tone: Tone; current?: string | null }) {
  const list = tracksFor(tone);
  const [sel, setSel] = useState(current && list.some((t) => t.key === current) ? current : "");
  return (
    <fieldset className="stack">
      <legend>Musique de la carte</legend>
      <div className="field">
        <label htmlFor="music">Quand l&apos;invité ouvre la carte</label>
        <select id="music" name="music" value={sel} onChange={(e) => setSel(e.target.value)}>
          <option value="">Aucune (silence)</option>
          {list.map((t) => <option key={t.key} value={t.key}>{t.label} : {t.blurb}</option>)}
        </select>
        <p className="hint">Ces musiques sont originales, créées pour eventAfrik : aucun droit à payer. Elle ne se lance qu&apos;après que l&apos;invité a touché la carte, et il peut la couper.</p>
      </div>
      {sel && <audio key={sel} controls preload="none" src={`/music/${sel}.mp3`} className="sample" aria-label="Écouter un extrait" />}
    </fieldset>
  );
}
