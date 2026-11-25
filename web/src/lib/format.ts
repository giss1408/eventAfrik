import type { PublicEvent, Session, Tone } from "./types";

const TZ: Record<PublicEvent["country"], string> = { CI: "Africa/Abidjan", CM: "Africa/Douala", SN: "Africa/Dakar" };
export const tzOf = (country: PublicEvent["country"] | undefined) => TZ[country ?? "CI"] ?? "Africa/Abidjan";

/** 25 000 FCFA, with a non-breaking space so an amount never wraps in the middle. */
export function fcfa(n: number): string {
  return new Intl.NumberFormat("fr-FR").format(n).replace(/[  ]/g, " ") + " FCFA";
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function dayLong(iso: string, tz: string): string {
  return cap(new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: tz }).format(new Date(iso)));
}
export function dateLong(isoDate: string): string {
  // a plain calendar date (no time): format as UTC so no timezone can shift the day
  return new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(isoDate + "T00:00:00Z"));
}
export function hour(iso: string, tz: string): string {
  return new Intl.DateTimeFormat("fr-FR", { hour: "2-digit", minute: "2-digit", timeZone: tz }).format(new Date(iso)).replace(":", "h");
}
export function dayKey(iso: string, tz: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: tz }).format(new Date(iso));
}

/** Programme grouped by day, in the event's own time zone. */
export function groupByDay(sessions: Session[], tz: string): { day: string; items: Session[] }[] {
  const out: { key: string; day: string; items: Session[] }[] = [];
  for (const s of [...sessions].sort((a, b) => a.starts_at.localeCompare(b.starts_at))) {
    const key = dayKey(s.starts_at, tz);
    let g = out.find((x) => x.key === key);
    if (!g) out.push((g = { key, day: dayLong(s.starts_at, tz), items: [] }));
    g.items.push(s);
  }
  return out;
}

export function headlineDate(e: PublicEvent): string | null {
  const first = [...e.sessions].sort((a, b) => a.starts_at.localeCompare(b.starts_at))[0];
  if (first) return dayLong(first.starts_at, tzOf(e.country));
  return e.starts_on ? dateLong(e.starts_on) : null;
}

export const KIND_LABEL: Record<PublicEvent["kind"], string> = { wedding: "Mariage", baptism: "Baptême", ceremony: "Cérémonie", funeral: "Hommage", corporate: "Événement" };

/** Words never cross between tones (concept, "Séparation UX"). */
export const COPY: Record<Tone, {
  rsvpTitle: string; rsvpQuestion: string; rsvpYes: string; rsvpNo: string; rsvpMaybe: string | null; rsvpDone: string;
  giveTitle: string; giveCta: string; giveHint: string; amounts: number[]; wallTitle: string; thanks: string; programme: string; openCta: string;
}> = {
  joyful: {
    rsvpTitle: "Votre réponse", rsvpQuestion: "Serez-vous des nôtres ?", rsvpYes: "Je viens", rsvpNo: "Je ne pourrai pas", rsvpMaybe: "Je ne sais pas encore", rsvpDone: "Merci, votre réponse est enregistrée.",
    giveTitle: "Contribuer à la cagnotte", giveCta: "Je contribue", giveHint: "Votre don aide les mariés. Vous recevrez un reçu.", amounts: [5000, 10000, 25000, 50000], wallTitle: "Ils ont contribué",
    thanks: "Merci pour votre contribution !", programme: "Programme", openCta: "Confirmer ma présence",
  },
  hommage: {
    rsvpTitle: "Votre présence", rsvpQuestion: "Pourrez-vous être présent(e) ?", rsvpYes: "Je serai présent(e)", rsvpNo: "Je ne pourrai pas venir", rsvpMaybe: null, rsvpDone: "Merci, la famille est informée.",
    giveTitle: "Dons de condoléances", giveCta: "Rendre hommage", giveHint: "Votre don est remis à la famille. Il reste anonyme sauf si vous donnez votre nom.", amounts: [5000, 10000, 25000, 50000], wallTitle: "Livre d'or",
    thanks: "Votre hommage a été enregistré.", programme: "Programme des cérémonies", openCta: "Informer la famille de ma présence",
  },
};

export const plural = (n: number, one: string, many: string) => `${n} ${n > 1 ? many : one}`;

/** A WhatsApp conversation with the message already written; the person only taps Send. */
export const waLink = (phoneE164: string, text: string) => `https://wa.me/${phoneE164.replace(/\D/g, "")}?text=${encodeURIComponent(text)}`;
