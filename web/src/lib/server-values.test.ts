import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { COPY } from "./format";
import { PAY_STATUS, PROVIDER } from "./labels";
import { copyFor, kindLabel, label, paymentState, statusOf, visualTone } from "./server-values";
import { templateOf } from "./templates";
import type { Tone } from "./types";

// The API may learn a new value before this site is deployed again: no page may crash or say something false.
describe("values this build does not know", () => {
  it("shows a status as in progress", () => {
    expect(statusOf(PAY_STATUS, "succeeded")).toEqual(PAY_STATUS.succeeded);
    expect(statusOf(PAY_STATUS, "under_review")).toEqual(["En cours de traitement", "chip-muted"]);
    expect(statusOf(PAY_STATUS, "toString")).toEqual(["En cours de traitement", "chip-muted"]);
  });

  it("shows a name as the server sent it, or the given words", () => {
    expect(label(PROVIDER, "orange")).toBe("Orange Money");
    expect(label(PROVIDER, "free_money")).toBe("free_money");
    expect(label(PROVIDER, "free_money", "Mobile Money")).toBe("Mobile Money");
  });

  it("calls a new kind of event an event", () => {
    expect(kindLabel("wedding")).toBe("Mariage");
    expect(kindLabel("graduation")).toBe("Événement");
  });

  it("words a new tone neutrally: neither a celebration nor a mourning", () => {
    expect(copyFor("joyful")).toBe(COPY.joyful);
    expect(copyFor("hommage")).toBe(COPY.hommage);
    const words = JSON.stringify(copyFor("celebration"));
    expect(words).not.toMatch(/décès|hommage|condoléances|défunt|mariés|des nôtres/i);
    expect(copyFor("celebration").rsvpYes).toBeTruthy();
  });

  it("dresses a new tone soberly", () => {
    expect(visualTone("joyful")).toBe("joyful");
    expect(visualTone("celebration")).toBe("hommage");
    expect(templateOf("indigo", "celebration" as Tone).key).toBe("sobre");
  });

  it("calls a payment finished only on a status it knows to be final", () => {
    expect(["succeeded", "pending", "declared", "disputed", "expired", "failed", "under_review"].map(paymentState)).toEqual([
      "paid", "pending", "declared", "disputed", "expired", "failed", "unknown",
    ]);
  });

  it("looks no status up in a table without a fallback", () => {
    const root = join(__dirname, "..");
    const offenders = (readdirSync(root, { recursive: true }) as string[])
      .filter((f) => /\.tsx?$/.test(f) && !f.includes(".test."))
      .filter((f) => /\b(?:[A-Z_]*(?:STATUS|STATE)|RSVP|COPY|KIND_LABEL)\[[^\]]+\]/.test(readFileSync(join(root, f), "utf8")))
      .filter((f) => !f.endsWith("server-values.ts"));
    expect(offenders).toEqual([]);
  });
});
