import { describe, expect, it } from "vitest";

import {
  clampPercent,
  formatChartAxisDate,
  formatChartTooltipDate,
  paymentShares,
} from "./accounting-utils";

describe("paymentShares", () => {
  it("computes rounded percentage pills and exact bar widths", () => {
    const shares = paymentShares({ cash: 4000, card: 5000, debt: 2000 });

    expect(shares.map((share) => share.key)).toEqual(["cash", "card", "debt"]);
    expect(shares.map((share) => share.percent)).toEqual([36, 45, 18]);
    expect(shares.reduce((total, share) => total + share.width, 0)).toBeCloseTo(100);
  });

  it("handles missing and negative amounts without NaN or negative widths", () => {
    const empty = paymentShares({ cash: 0, card: 0, debt: 0 });
    expect(empty.map((share) => [share.percent, share.width])).toEqual([
      [0, 0],
      [0, 0],
      [0, 0],
    ]);

    const withReversal = paymentShares({ cash: -500, card: 1500, debt: 500 });
    expect(withReversal.map((share) => share.percent)).toEqual([0, 75, 25]);
    expect(withReversal.every((share) => share.width >= 0)).toBe(true);
  });
});

describe("clampPercent", () => {
  it("keeps progress values inside the visual range", () => {
    expect(clampPercent("100.0")).toBe(100);
    expect(clampPercent("87.4")).toBe(87.4);
    expect(clampPercent(140)).toBe(100);
    expect(clampPercent(-5)).toBe(0);
    expect(clampPercent("not-a-number")).toBe(0);
  });
});

describe("chart date labels", () => {
  it("formats sparse and dense axis labels without timezone conversion", () => {
    expect(formatChartAxisDate("2026-12-19", false)).toBe("19.12");
    expect(formatChartAxisDate("2026-12-19", true)).toBe("19");
    expect(formatChartAxisDate("2026-01-02", true)).toBe("2");
  });

  it("formats full tooltip dates and keeps invalid input visible", () => {
    expect(formatChartTooltipDate("2026-12-19")).toBe("19.12.2026");
    expect(formatChartTooltipDate("not-a-date")).toBe("not-a-date");
    expect(formatChartAxisDate("2026-13-40", false)).toBe("2026-13-40");
  });
});
