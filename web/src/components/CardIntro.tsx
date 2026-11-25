"use client";

import { useEffect, useRef, useState } from "react";
import { CardArt } from "./CardArt";
import type { Tone } from "@/lib/types";

type Phase = "show" | "opening" | "gone";

/**
 * The opening of the card. The page is already in the HTML (readable by anyone, and by link previews); this lays over it, waits for a tap, then
 * parts like a cloth (joyful) or fades slowly (hommage). Seen once per visit; skippable; still, not animated, for those who ask for less motion.
 */
export function CardIntro({ tone, template, lead, names, when, openLabel, storageKey, photo }: {
  tone: Tone; template: string; lead: string; names: string; when?: string | null; openLabel: string; storageKey: string | null; photo?: string | null;
}) {
  const [phase, setPhase] = useState<Phase>("show");
  const btn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    try {
      if (storageKey && sessionStorage.getItem(storageKey)) return setPhase("gone");
    } catch {}
    btn.current?.focus({ preventScroll: true });
  }, [storageKey]);

  function open() {
    try {
      if (storageKey) sessionStorage.setItem(storageKey, "1");
    } catch {}
    setPhase("opening");
    window.dispatchEvent(new Event("card:open")); // the music (if any) starts now: this tap is the permission browsers want
    setTimeout(() => setPhase("gone"), tone === "hommage" ? 1700 : 1150);
  }

  if (phase === "gone") return null;
  return (
    <div className="intro" data-phase={phase} role="dialog" aria-modal="true" aria-label={tone === "hommage" ? "Annonce de la famille" : "Votre invitation"}
      onKeyDown={(e) => { if (e.key === "Escape") open(); }}>
      <div className="intro-panel intro-l" aria-hidden="true" />
      <div className="intro-panel intro-r" aria-hidden="true" />
      <div className="intro-center">
        {photo ? <img className="portrait" src={photo} alt="" width={132} height={132} /> : <CardArt template={template} />}
        <p className="intro-for">{lead}</p>
        <h2 className="intro-names">{names}</h2>
        {when && <p className="intro-when">{when}</p>}
        <button ref={btn} className="btn btn-saffron" onClick={open}>{openLabel}</button>
        <button className="intro-skip" onClick={open}>Passer</button>
      </div>
    </div>
  );
}
