// The two signed-in areas of the site and their separate sessions. No "server-only" import: the proxy uses it too.
export const AREAS = {
  organizer: { root: "/app", at: "ea_at", rt: "ea_rt" },
  team: { root: "/equipe", at: "ea_team_at", rt: "ea_team_rt" },
} as const;
export type Area = (typeof AREAS)[keyof typeof AREAS];

export const areaOf = (path: string): Area | null => Object.values(AREAS).find((a) => path === a.root || path.startsWith(a.root + "/")) ?? null;

export const PRICE_MAX = 10_000_000;

/** A price in FCFA as typed ("5 000"). An empty or odd value is null: it must never silently become "free". */
export function parsePrice(v: unknown): number | null {
  if (typeof v !== "string") return null;
  const s = v.replace(/[\s  ]/g, "");
  if (!/^\d{1,8}$/.test(s)) return null;
  const n = Number(s);
  return n <= PRICE_MAX ? n : null;
}

/** Seconds during which the API still accepts changes after the last proof of identity (its step-up window). The API decides; this is for the screen. */
export function unlockedSeconds(token: string | undefined, now: number, window = 300): number {
  try {
    const at = Number(JSON.parse(Buffer.from(token!.split(".")[1]!, "base64url").toString("utf8")).auth_time);
    return Number.isFinite(at) ? Math.max(0, Math.min(window, at + window - now)) : 0;
  } catch {
    return 0;
  }
}
