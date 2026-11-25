import { describe, expect, it } from "vitest";
import { isoToLocal, localToIso, parseGuestLines, parsePin } from "./parse";

describe("parseGuestLines", () => {
  it("reads name, phone, group and seats in any column order", () => {
    const { guests, errors } = parseGuestLines("Awa Koné; 07 01 02 03 04; Famille; 2\nYao Traoré, Collègues, +225 05 05 05 05\nTante Mariam");
    expect(errors).toEqual([]);
    expect(guests).toEqual([
      { display_name: "Awa Koné", phone: "07 01 02 03 04", group_label: "Famille", party_size: 2 },
      { display_name: "Yao Traoré", group_label: "Collègues", phone: "+225 05 05 05 05" },
      { display_name: "Tante Mariam" },
    ]);
  });
  it("names the line it cannot use and keeps the others", () => {
    const { guests, errors } = parseGuestLines("A; 07 01 02 03 04\nBon Nom; 99\n\nAutre Nom; 3");
    expect(guests).toEqual([{ display_name: "Autre Nom", party_size: 3 }]);  // line 1 (name too short) and line 2 (99 seats) are reported, not guessed
    expect(errors[0]).toContain("Ligne 1");
    expect(errors.some((e) => e.includes("Ligne 2") && e.includes("entre 1 et 20"))).toBe(true);
  });
  it("refuses more than 500 lines at once", () => {
    const many = Array.from({ length: 501 }, (_, i) => `Invité ${i}`).join("\n");
    expect(parseGuestLines(many).errors[0]).toContain("500");
  });
});

describe("parsePin", () => {
  it("reads coordinates and Google Maps links", () => {
    expect(parsePin("5.3599, -4.0083")).toEqual({ lat: 5.3599, lng: -4.0083 });
    expect(parsePin("https://www.google.com/maps/place/Cocody/@5.3612,-3.9876,15z")).toEqual({ lat: 5.3612, lng: -3.9876 });
    expect(parsePin("pas de pin")).toBeNull();
    expect(parsePin("95.0, 10.0")).toBeNull();
  });
});

describe("times", () => {
  it("converts to and from the event's country", () => {
    expect(localToIso("2027-07-12T15:00", "CI")).toBe("2027-07-12T15:00:00+00:00");
    expect(localToIso("2027-07-12T15:00", "CM")).toBe("2027-07-12T15:00:00+01:00");
    expect(localToIso("nope", "CI")).toBeNull();
    expect(isoToLocal("2027-07-12T15:00:00+00:00", "CM")).toBe("2027-07-12T16:00");
    expect(isoToLocal(localToIso("2027-07-12T15:00", "CM")!, "CM")).toBe("2027-07-12T15:00");
  });
});
