import { describe, expect, it } from "vitest";
import { TRACKS, trackOf, tracksFor } from "./music";

describe("music", () => {
  it("has the same split as the API: two joyful loops, one for hommage", () => {
    expect(tracksFor("joyful").map((t) => t.key)).toEqual(["kora", "fete"]);
    expect(tracksFor("hommage").map((t) => t.key)).toEqual(["recueil"]);
  });
  it("never lets a track cross tones, and silence is the default", () => {
    expect(trackOf("recueil", "joyful")).toBeNull();
    expect(trackOf("kora", "hommage")).toBeNull();
    expect(trackOf(null, "joyful")).toBeNull();
    expect(trackOf("kora", "joyful")?.key).toBe("kora");
  });
  it("plays the hommage track quietly", () => {
    expect(TRACKS.find((t) => t.key === "recueil")!.volume).toBeLessThan(0.4);
  });
});
