const pad = (n: number) => String(n).padStart(2, "0");
export const ymd = (y: number, m: number, d: number) => `${y}-${pad(m)}-${pad(d)}`;

const MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
export const monthLabel = (y: number, m: number) => `${MONTHS[m - 1]} ${y}`;
export const WEEKDAYS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."];

/** Today in West Africa (UTC+0 in CI and SN, UTC+1 in CM: a one-hour error cannot move a date here except around midnight, and the API is the authority). */
export function today(now: Date = new Date()): string {
  return now.toISOString().slice(0, 10);
}

/** `?m=2027-07`, or the current month when missing or silly. Never before the current month, never more than 30 months ahead. */
export function parseMonth(raw: string | undefined, now: Date = new Date()): { y: number; m: number } {
  const t = today(now);
  const cur = { y: Number(t.slice(0, 4)), m: Number(t.slice(5, 7)) };
  const mm = raw?.match(/^(\d{4})-(0[1-9]|1[0-2])$/);
  if (!mm) return cur;
  const v = { y: Number(mm[1]), m: Number(mm[2]) };
  const idx = (x: { y: number; m: number }) => x.y * 12 + x.m;
  if (idx(v) < idx(cur)) return cur;
  if (idx(v) > idx(cur) + 30) return cur;
  return v;
}

export function shiftMonth(y: number, m: number, delta: number): { y: number; m: number } {
  const i = y * 12 + (m - 1) + delta;
  return { y: Math.floor(i / 12), m: (i % 12) + 1 };
}
export const monthParam = (v: { y: number; m: number }) => `${v.y}-${pad(v.m)}`;

/** Weeks starting on Monday; null for the empty cells before the 1st and after the last day. */
export function monthGrid(y: number, m: number): (number | null)[][] {
  const first = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7; // Monday = 0
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const cells: (number | null)[] = [...Array(first).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];
  while (cells.length % 7) cells.push(null);
  return Array.from({ length: cells.length / 7 }, (_, w) => cells.slice(w * 7, w * 7 + 7));
}

export function monthRange(y: number, m: number): { from: string; to: string } {
  return { from: ymd(y, m, 1), to: ymd(y, m, new Date(Date.UTC(y, m, 0)).getUTCDate()) };
}

export const isDate = (s: string) => /^\d{4}-\d{2}-\d{2}$/.test(s) && !Number.isNaN(Date.parse(s + "T00:00:00Z"));
