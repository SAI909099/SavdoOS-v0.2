import { describe, expect, it } from "vitest";

import { formatUzs } from "./money";

describe("formatUzs", () => {
  it("groups thousands without decimals", () => {
    // uz-UZ uses a non-breaking-ish space as the group separator; don't pin the exact codepoint.
    expect(formatUzs("1234567")).toMatch(/^1\D?234\D?567 so'm$/);
  });

  it("keeps zero readable instead of hiding it", () => {
    expect(formatUzs(0)).toBe("0 so'm");
  });

  it("never renders NaN to a cashier", () => {
    expect(formatUzs("not-a-number")).toBe("—");
  });
});
