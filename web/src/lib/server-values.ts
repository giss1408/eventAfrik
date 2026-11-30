import { COPY, KIND_LABEL } from "./format";
import type { Tone } from "./types";

// The API can learn a new tone, kind, status or name before this site is deployed again. Every value read from it and shown or
// looked up goes through here, so no page crashes or says something false about it.

type Status = [label: string, chip: string];

const own = <T,>(table: Record<string, T>, key: string): T | undefined => (Object.hasOwn(table, key) ? table[key] : undefined);

/** The words of a name, else [fallback], else the value as the server sent it. */
export const label = (table: Record<string, string>, value: string, fallback: string = value): string => own(table, value) ?? fallback;

export const statusOf = (table: Record<string, Status>, value: string): Status => own(table, value) ?? ["En cours de traitement", "chip-muted"];

export const kindLabel = (kind: string): string => label(KIND_LABEL, kind, "Événement");

/** For a tone added later: words that fit a celebration and a mourning alike (concept: the two never share wording). */
const NEUTRAL: (typeof COPY)[Tone] = {
  rsvpTitle: "Votre réponse", rsvpQuestion: "Serez-vous présent(e) ?", rsvpYes: "Je serai présent(e)", rsvpNo: "Je ne pourrai pas venir", rsvpMaybe: null,
  rsvpDone: "Merci, votre réponse est enregistrée.",
  giveTitle: "Contribuer", giveCta: "Je contribue", giveHint: "Votre contribution est remise aux organisateurs. Vous recevrez un reçu.", amounts: [5000, 10000, 25000, 50000],
  wallTitle: "Contributions", thanks: "Merci pour votre contribution.", programme: "Programme", openCta: "Confirmer ma présence",
};

export const copyFor = (tone: string): (typeof COPY)[Tone] => own(COPY, tone) ?? NEUTRAL;

/** Colours, type and card: a tone added later is dressed soberly. */
export const visualTone = (tone: string): Tone => (tone === "joyful" ? "joyful" : "hommage");

const PAYMENT = { succeeded: "paid", pending: "pending", declared: "declared", disputed: "disputed", expired: "expired", failed: "failed" } as const;

export type PaymentState = (typeof PAYMENT)[keyof typeof PAYMENT] | "unknown";

/** `unknown` is never final and never a reason to pay: the page says it is being checked. */
export const paymentState = (status: string): PaymentState => own<PaymentState>(PAYMENT, status) ?? "unknown";
