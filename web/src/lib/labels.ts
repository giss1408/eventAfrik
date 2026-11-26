import type { Role } from "./org-types";

export const ROLE: Record<Role, string> = { owner: "Organisateur principal", lead: "Chef de famille", treasurer: "Trésorier", member: "Membre du comité" };
export const EVENT_STATUS: Record<string, [string, string]> = {
  draft: ["Brouillon", "chip-draft"], published: ["En ligne", "chip-ok"], closed: ["Clos", "chip-muted"], suspended: ["Suspendu", "chip-danger"],
};
export const RSVP: Record<string, [string, string]> = { pending: ["En attente", "chip-muted"], yes: ["Vient", "chip-ok"], maybe: ["Peut-être", "chip-draft"], no: ["Ne vient pas", "chip-danger"] };
export const PAY_STATUS: Record<string, [string, string]> = {
  pending: ["En attente", "chip-draft"], declared: ["À confirmer", "chip-draft"], succeeded: ["Reçu", "chip-ok"], failed: ["Échoué", "chip-danger"], expired: ["Expiré", "chip-muted"], disputed: ["À vérifier", "chip-danger"],
};
export const WD_STATUS: Record<string, [string, string]> = {
  requested: ["Signatures en attente", "chip-draft"], approved: ["Signé, en attente de paiement", "chip-ok"], paid: ["Payé", "chip-ok"], rejected: ["Refusé", "chip-danger"], cancelled: ["Annulé", "chip-muted"],
};
export const PROVIDER: Record<string, string> = { wave: "Wave", orange: "Orange Money", mtn: "MTN MoMo", moov: "Moov Money" };
export const KIND: Record<string, string> = { wedding: "Mariage", baptism: "Baptême", ceremony: "Cérémonie", funeral: "Hommage", corporate: "Entreprise" };

export const VENDOR_CATEGORY: Record<string, string> = {
  traiteur: "Traiteur", fleuriste: "Fleuriste", salle: "Salle de réception", photo: "Photo et vidéo", dj: "DJ et animation",
  decor: "Décoration", transport: "Transport", tenue: "Tenues et couture", autre: "Autre",
};
export const VENDOR_STATUS: Record<string, [string, string]> = { pending: ["En attente de vérification", "chip-draft"], verified: ["Vérifié", "chip-ok"], suspended: ["Suspendu", "chip-danger"] };

export const QUOTE_STATUS: Record<string, [string, string]> = {
  draft: ["Brouillon", "chip-muted"], sent: ["Envoyé, en attente de réponse", "chip-draft"], accepted: ["Accepté", "chip-ok"], declined: ["Refusé", "chip-danger"], expired: ["Expiré", "chip-muted"],
};
export const FULFILLMENT: Record<string, string> = { received: "Commande reçue", preparing: "En préparation", delivered: "Livrée" };
export const INVOICE_STATUS: Record<string, [string, string]> = { open: ["À régler", "chip-draft"], paid: ["Payée", "chip-ok"] };
export const PAY_KIND: Record<string, string> = { deposit: "Acompte", balance: "Solde", other: "Paiement" };
export const PAY_STATE: Record<string, [string, string]> = { pending: ["En attente", "chip-draft"], declared: ["À confirmer", "chip-draft"], succeeded: ["Reçu", "chip-ok"], failed: ["Échoué", "chip-danger"], expired: ["Expiré", "chip-muted"], disputed: ["À vérifier", "chip-danger"] };
