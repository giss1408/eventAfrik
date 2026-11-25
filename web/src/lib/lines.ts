export interface LineInput {
  description: string;
  quantity: number;
  unit_price_xof: number;
}

const num = (s: string) => {
  const t = s.replace(/[\s  ]/g, "");
  return /^\d{1,12}$/.test(t) ? Number(t) : NaN;
};

/**
 * The lines of a quote typed into the form: three columns that line up (description, quantity, unit price). A fully empty row is skipped; a row with something
 * missing is reported by number so the person can fix it. The SERVER recomputes every total: this only shapes the request.
 */
export function readLines(desc: string[], qty: string[], price: string[]): { lines: LineInput[]; error?: string } {
  const lines: LineInput[] = [];
  for (let i = 0; i < desc.length; i++) {
    const d = (desc[i] ?? "").trim();
    const q = (qty[i] ?? "").trim();
    const p = (price[i] ?? "").trim();
    if (!d && !p) continue; // the quantity is pre-filled with 1, so a row with neither a description nor a price is an untouched row, not a mistake
    const n = lines.length + 1;
    if (d.length < 2) return { lines, error: `Ligne ${i + 1} : décrivez la prestation.` };
    const quantity = q === "" ? 1 : num(q);
    const unit = num(p);
    if (!Number.isInteger(quantity) || quantity < 1 || quantity > 100_000) return { lines, error: `Ligne ${i + 1} : la quantité doit être un nombre entier entre 1 et 100 000.` };
    if (!Number.isInteger(unit) || unit < 0 || unit > 1_000_000_000) return { lines, error: `Ligne ${i + 1} : indiquez le prix unitaire en FCFA.` };
    void n;
    lines.push({ description: d.slice(0, 200), quantity, unit_price_xof: unit });
  }
  if (!lines.length) return { lines, error: "Ajoutez au moins une ligne au devis." };
  if (lines.length > 50) return { lines, error: "Un devis compte 50 lignes au plus." };
  return { lines };
}

/** Preview of the totals while typing. The server's figures are the ones that count. */
export function previewTotals(lines: { quantity: number; price: number }[], vatBps: number) {
  const subtotal = lines.reduce((s, l) => s + l.quantity * l.price, 0);
  const vat = Math.floor((subtotal * vatBps + 5000) / 10000);
  return { subtotal, vat, total: subtotal + vat };
}
