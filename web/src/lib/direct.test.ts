import { describe, expect, it } from "vitest";
import { localNumber, telHref } from "./direct";

describe("direct payments", () => {
  it("writes an ivorian number as the operator app asks for it", () => {
    expect(localNumber("+2250701020304")).toBe("07 01 02 03 04");
    expect(localNumber("+221771234567")).toBe("+221771234567");
  });
  it("encodes the # of a menu code so the dialer keeps it", () => {
    expect(telHref("#144#")).toBe("tel:%23144%23");
    expect(telHref("*133#")).toBe("tel:*133%23");
  });
});
