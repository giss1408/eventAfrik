import type { Tone } from "./types";

export interface Track {
  key: string;
  label: string;
  tone: Tone;
  blurb: string;
  /** playback volume (0 to 1): the hommage pad is louder on the file, so it is played much lower */
  volume: number;
}

/** The three original loops (web/scripts/make-music.py). One tone each, like the templates; silence is the default. */
export const TRACKS: Track[] = [
  { key: "kora", label: "Kora", tone: "joyful", blurb: "Cordes pincées, calme et chaleureux.", volume: 0.6 },
  { key: "fete", label: "Fête", tone: "joyful", blurb: "Entraînant, avec une petite percussion.", volume: 0.55 },
  { key: "recueil", label: "Recueillement", tone: "hommage", blurb: "De longues nappes douces, sans rythme.", volume: 0.3 },
];

export const tracksFor = (tone: Tone) => TRACKS.filter((t) => t.tone === tone);
export const trackOf = (key: string | null | undefined, tone: Tone): Track | null => TRACKS.find((t) => t.key === key && t.tone === tone) ?? null;
