export interface GuestInput {
  display_name: string;
  phone?: string;
  group_label?: string;
  party_size?: number;
}

/**
 * One guest per line, columns separated by `;` `,` or a tab, in any order of effort:
 *   Awa Koné; 07 01 02 03 04; Famille; 2
 * The name comes first. A column of digits and spaces is the phone, a small number is the seats, anything else is the group.
 * Returns what could be read and, for each line that could not, a message that names the line.
 */
export function parseGuestLines(text: string): { guests: GuestInput[]; errors: string[] } {
  const guests: GuestInput[] = [];
  const errors: string[] = [];
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  lines.forEach((line, i) => {
    const cols = line.split(/\s*[;\t]\s*|\s*,\s*(?=\D)/).map((c) => c.trim()).filter(Boolean);
    const name = cols.shift() ?? "";
    if (name.length < 2) return errors.push(`Ligne ${i + 1} : il manque le nom.`);
    const g: GuestInput = { display_name: name.slice(0, 80) };
    for (const c of cols) {
      const digits = c.replace(/[\s.\-()]/g, "").replace(/^\+/, "");
      if (/^\d{8,15}$/.test(digits)) g.phone ??= c;
      else if (/^\d{1,2}$/.test(c)) g.party_size ??= Number(c);
      else g.group_label ??= c.slice(0, 40);
    }
    if (g.party_size !== undefined && (g.party_size < 1 || g.party_size > 20)) return errors.push(`Ligne ${i + 1} : le nombre de places doit être entre 1 et 20.`);
    guests.push(g);
  });
  if (guests.length > 500) return { guests: [], errors: ["Collez 500 invités au plus à la fois."] };
  return { guests, errors };
}

/** A pin pasted from Google Maps: "5.3599, -4.0083", or a maps link that holds `@5.3599,-4.0083`. */
export function parsePin(raw: string): { lat: number; lng: number } | null {
  const m = raw.match(/(-?\d{1,2}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)/) ?? raw.match(/@(-?\d+\.\d+),(-?\d+\.\d+)/);
  if (!m) return null;
  const lat = Number(m[1]);
  const lng = Number(m[2]);
  return Math.abs(lat) <= 90 && Math.abs(lng) <= 180 ? { lat, lng } : null;
}

// Local offsets in hours from UTC (none of the three countries uses daylight saving time).
const OFFSET: Record<string, number> = { CI: 0, SN: 0, CM: 1 };

/** `2027-07-12T15:00` typed in the event's country -> an ISO time with its offset, as the API requires. */
export function localToIso(local: string, country: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(local)) return null;
  const h = OFFSET[country] ?? 0;
  return `${local}:00${h >= 0 ? "+" : "-"}${String(Math.abs(h)).padStart(2, "0")}:00`;
}

/** And back, for editing: an ISO time -> the `datetime-local` value in the event's country. */
export function isoToLocal(iso: string, country: string): string {
  const d = new Date(new Date(iso).getTime() + (OFFSET[country] ?? 0) * 3600_000);
  return d.toISOString().slice(0, 16);
}

export const digitsOnly = (s: string) => s.replace(/[^\d]/g, "");
