import { describe, expect, it } from "vitest";
import { TEMPLATES, defaultTemplate, templateOf, templatesFor } from "./templates";

describe("card templates", () => {
  it("has unique keys and the same split as the API (4 joyful, 3 hommage)", () => {
    expect(new Set(TEMPLATES.map((t) => t.key)).size).toBe(TEMPLATES.length);
    expect(templatesFor("joyful").map((t) => t.key)).toEqual(["indigo", "kente", "wax", "ivoire"]);
    expect(templatesFor("hommage").map((t) => t.key)).toEqual(["sobre", "bougie", "olivier"]);
  });
  it("defaults to the tone's own card", () => {
    expect(defaultTemplate("joyful")).toBe("indigo");
    expect(defaultTemplate("hommage")).toBe("sobre");
  });
  it("never lets a template cross tones, whatever the stored value", () => {
    expect(templateOf("kente", "hommage").key).toBe("sobre");
    expect(templateOf("bougie", "joyful").key).toBe("indigo");
    expect(templateOf(undefined, "joyful").key).toBe("indigo");
    expect(templateOf("wax", "joyful").key).toBe("wax");
  });
  it("gives every template three colours", () => {
    for (const t of TEMPLATES) expect(t.swatch.every((c) => /^#[0-9a-f]{6}$/i.test(c))).toBe(true);
  });
});
