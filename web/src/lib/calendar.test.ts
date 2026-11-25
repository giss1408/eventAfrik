import { describe, expect, it } from "vitest";
import { isDate, monthGrid, monthLabel, monthRange, parseMonth, shiftMonth, today } from "./calendar";

const NOW = new Date("2026-11-25T10:00:00Z");

describe("calendar", () => {
  it("lays out July 2027 with Monday first (the 1st is a Thursday)", () => {
    const g = monthGrid(2027, 7);
    expect(g[0]).toEqual([null, null, null, 1, 2, 3, 4]);
    expect(g.at(-1)!.filter(Boolean).at(-1)).toBe(31);
    expect(g.every((w) => w.length === 7)).toBe(true);
    expect(g.flat().filter(Boolean)).toHaveLength(31);
  });
  it("handles a month that starts on Monday and a leap February", () => {
    expect(monthGrid(2027, 2)[0]![0]).toBe(1); // 1 Feb 2027 is a Monday
    expect(monthGrid(2028, 2).flat().filter(Boolean)).toHaveLength(29);
  });
  it("ranges and labels", () => {
    expect(monthRange(2028, 2)).toEqual({ from: "2028-02-01", to: "2028-02-29" });
    expect(monthLabel(2027, 7)).toBe("juillet 2027");
  });
  it("moves across year ends", () => {
    expect(shiftMonth(2026, 12, 1)).toEqual({ y: 2027, m: 1 });
    expect(shiftMonth(2027, 1, -1)).toEqual({ y: 2026, m: 12 });
  });
  it("keeps the month parameter inside a sane window", () => {
    expect(parseMonth("2027-07", NOW)).toEqual({ y: 2027, m: 7 });
    expect(parseMonth("2020-01", NOW)).toEqual({ y: 2026, m: 11 }); // not in the past
    expect(parseMonth("2099-01", NOW)).toEqual({ y: 2026, m: 11 });
    expect(parseMonth("../../etc", NOW)).toEqual({ y: 2026, m: 11 });
    expect(parseMonth(undefined, NOW)).toEqual({ y: 2026, m: 11 });
  });
  it("validates dates", () => {
    expect(today(NOW)).toBe("2026-11-25");
    expect(isDate("2027-07-12")).toBe(true);
    expect(isDate("2027-13-01")).toBe(false);
    expect(isDate("12/07/2027")).toBe(false);
  });
});
