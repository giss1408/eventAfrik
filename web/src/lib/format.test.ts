import { describe, expect, it } from "vitest";
import { COPY, fcfa, groupByDay, hour, dateLong, plural, tzOf } from "./format";
import type { Session } from "./types";

const s = (id: number, starts_at: string): Session => ({ id, label: "x", starts_at, ends_at: null, venue_name: null, address: null, lat: null, lng: null, maps_url: null });

describe("format", () => {
  it("writes amounts with a non-breaking space", () => {
    expect(fcfa(25000)).toBe("25 000 FCFA");
    expect(fcfa(1500000)).toBe("1 500 000 FCFA");
  });
  it("shows hours in the event's own time zone", () => {
    expect(hour("2027-07-12T15:00:00+00:00", tzOf("CI"))).toBe("15h00");
    expect(hour("2027-07-12T15:00:00+00:00", tzOf("CM"))).toBe("16h00");
  });
  it("groups the programme by local day, in order", () => {
    const g = groupByDay([s(2, "2027-07-13T09:00:00+00:00"), s(1, "2027-07-12T23:30:00+00:00"), s(3, "2027-07-12T10:00:00+00:00")], "Africa/Abidjan");
    expect(g.map((x) => x.items.map((i) => i.id))).toEqual([[3, 1], [2]]);
    expect(g[0]!.day).toBe("Lundi 12 juillet 2027");
  });
  it("a calendar date does not shift with the time zone", () => {
    expect(dateLong("2026-11-20")).toBe("20 novembre 2026");
  });
  it("agrees singular and plural", () => {
    expect(plural(1, "contribution", "contributions")).toBe("1 contribution");
    expect(plural(3, "contribution", "contributions")).toBe("3 contributions");
  });
  it("never lets festive words into the hommage tone", () => {
    const festive = /merci pour votre contribution|des nôtres|je viens|🎉|félicitations|mariés/i;
    for (const v of Object.values(COPY.hommage)) for (const s of [v].flat()) if (typeof s === "string") expect(s).not.toMatch(festive);
  });
});
