import type { Tone } from "./types";
import { visualTone } from "./server-values";

export interface CardTemplate {
  key: string;
  label: string;
  tone: Tone;
  blurb: string;
  /** three colours for the little swatch in the picker, and for the Status image */
  swatch: [string, string, string];
}

/** One registry for the picker, the preview, the Status image and the API's rule (a template belongs to exactly one tone). */
export const TEMPLATES: CardTemplate[] = [
  { key: "indigo", label: "Indigo et safran", tone: "joyful", blurb: "Le tissu teint à l'indigo, un bandeau tissé et du safran.", swatch: ["#141b4d", "#263380", "#f2a900"] },
  { key: "kente", label: "Kenté", tone: "joyful", blurb: "Vert profond, or et rouge : les bandes du kenté.", swatch: ["#0b3d24", "#c1272d", "#f2b705"] },
  { key: "wax", label: "Wax", tone: "joyful", blurb: "Turquoise et corail, le motif du pagne wax.", swatch: ["#0e5a63", "#ef6c4d", "#f6c453"] },
  { key: "ivoire", label: "Ivoire et or", tone: "joyful", blurb: "Sobre et luxueux : noir profond, filets d'or.", swatch: ["#1b1b1f", "#c9a24a", "#f4efe4"] },
  { key: "sobre", label: "Sobre", tone: "hommage", blurb: "Papier clair, ardoise, une seule couleur d'olivier.", swatch: ["#f1f1ee", "#272b31", "#5e6b4a"] },
  { key: "bougie", label: "Bougie", tone: "hommage", blurb: "Une bougie qui veille, sur un fond sombre et doux.", swatch: ["#23262b", "#e8c98a", "#f3efe6"] },
  { key: "olivier", label: "Branche d'olivier", tone: "hommage", blurb: "Une branche d'olivier dessinée lentement, en signe de paix.", swatch: ["#eceee6", "#5e6b4a", "#272b31"] },
];

export const templatesFor = (tone: Tone) => TEMPLATES.filter((t) => t.tone === tone);
export const defaultTemplate = (tone: Tone) => (tone === "hommage" ? "sobre" : "indigo");
export const templateOf = (key: string | undefined, tone: Tone): CardTemplate => {
  const dressed = visualTone(tone); // a tone added on the server later has no card of its own
  return TEMPLATES.find((t) => t.key === key && t.tone === dressed) ?? TEMPLATES.find((t) => t.key === defaultTemplate(dressed))!;
};
