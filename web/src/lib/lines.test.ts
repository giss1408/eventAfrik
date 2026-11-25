import { describe, expect, it } from "vitest";
import { previewTotals, readLines } from "./lines";

describe("readLines", () => {
  it("reads rows, skips empty ones, tolerates spaces in numbers and a missing quantity", () => {
    const r = readLines(["Buffet", "", "Service"], ["200", "", ""], ["4 500", "", "100 000"]);
    expect(r.error).toBeUndefined();
    expect(r.lines).toEqual([{ description: "Buffet", quantity: 200, unit_price_xof: 4500 }, { description: "Service", quantity: 1, unit_price_xof: 100000 }]);
  });
  it("ignores an untouched row even though its quantity is pre-filled with 1", () => {
    const r = readLines(["Cocktail", ""], ["50", "1"], ["6000", ""]);
    expect(r.error).toBeUndefined();
    expect(r.lines).toEqual([{ description: "Cocktail", quantity: 50, unit_price_xof: 6000 }]);
    expect(readLines(["", ""], ["1", "1"], ["", ""]).error).toContain("au moins une ligne");
    expect(readLines([""], ["3"], ["500"]).error).toContain("Ligne 1"); // a price without a description IS a mistake
  });
  it("names the row that is wrong", () => {
    expect(readLines(["Buffet"], ["0"], ["10"]).error).toContain("Ligne 1");
    expect(readLines(["Buffet", "X"], ["1", "1"], ["10", "10"]).error).toContain("Ligne 2");
    expect(readLines(["Buffet"], ["1"], ["abc"]).error).toContain("prix unitaire");
    expect(readLines(["Buffet"], ["1.5"], ["10"]).error).toContain("entier");
    expect(readLines([""], [""], [""]).error).toContain("au moins une ligne");
  });
  it("refuses more than 50 rows", () => {
    const n = Array.from({ length: 51 }, () => "Plat");
    expect(readLines(n, n.map(() => "1"), n.map(() => "10")).error).toContain("50");
  });
});

describe("previewTotals", () => {
  it("rounds VAT half up to the franc, like the server", () => {
    expect(previewTotals([{ quantity: 1, price: 5 }], 1800)).toEqual({ subtotal: 5, vat: 1, total: 6 });
    expect(previewTotals([{ quantity: 2, price: 25000 }, { quantity: 1, price: 10001 }], 1800)).toEqual({ subtotal: 60001, vat: 10800, total: 70801 });
    expect(previewTotals([], 0).total).toBe(0);
  });
});
