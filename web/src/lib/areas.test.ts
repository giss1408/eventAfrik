import { describe, expect, it } from "vitest";
import { AREAS, areaOf, parsePrice, unlockedSeconds } from "./areas";

const token = (claims: object) => `x.${Buffer.from(JSON.stringify(claims)).toString("base64url")}.y`;

describe("signed-in areas", () => {
  it("keeps the team's session apart from the organizer's", () => {
    expect(areaOf("/app")).toBe(AREAS.organizer);
    expect(areaOf("/app/evenements/1")).toBe(AREAS.organizer);
    expect(areaOf("/equipe")).toBe(AREAS.team);
    expect(areaOf("/equipe/connexion")).toBe(AREAS.team);
    expect(AREAS.team.at).not.toBe(AREAS.organizer.at);
    expect(AREAS.team.rt).not.toBe(AREAS.organizer.rt);
  });
  it("is nobody's area elsewhere, even with a look-alike address", () => {
    for (const p of ["/", "/e/abc", "/p/ABC", "/application", "/equipes"]) expect(areaOf(p)).toBeNull();
  });
});

describe("a price typed by the team", () => {
  it("reads francs with spaces, zero meaning free", () => {
    expect(parsePrice("5 000")).toBe(5000);
    expect(parsePrice("10 000")).toBe(10000);
    expect(parsePrice("0")).toBe(0);
  });
  it("refuses what is not a whole amount in range, and never reads an empty box as free", () => {
    for (const v of ["", "  ", "-5", "1,5", "1.5", "abc", "10000001", null]) expect(parsePrice(v)).toBeNull();
  });
});

describe("how long a fresh proof still opens changes", () => {
  it("counts down five minutes from the last proof", () => {
    expect(unlockedSeconds(token({ auth_time: 1000 }), 1000)).toBe(300);
    expect(unlockedSeconds(token({ auth_time: 1000 }), 1250)).toBe(50);
    expect(unlockedSeconds(token({ auth_time: 1000 }), 1301)).toBe(0);
  });
  it("is closed for a missing or unreadable token", () => {
    expect(unlockedSeconds(undefined, 1000)).toBe(0);
    expect(unlockedSeconds("garbage", 1000)).toBe(0);
    expect(unlockedSeconds(token({}), 1000)).toBe(0);
  });
});
