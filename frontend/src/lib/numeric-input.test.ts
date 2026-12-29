import { describe, expect, it } from "vitest";

import {
  formatDecimalInput,
  formatIntegerInput,
  normalizeDecimalInput,
  normalizeIntegerInput,
} from "./numeric-input";

describe("integer numeric input formatting", () => {
  it("groups thousands with dots and strips them for the API", () => {
    expect(formatIntegerInput("1000000")).toBe("1.000.000");
    expect(formatIntegerInput("999")).toBe("999");
    expect(formatIntegerInput("123456789")).toBe("123.456.789");
    expect(normalizeIntegerInput("1.000.000")).toBe("1000000");
    expect(normalizeIntegerInput("123.456.789")).toBe("123456789");
  });

  it("continues grouping when digits are appended after a separator", () => {
    expect(formatIntegerInput("1.0005")).toBe("10.005");
    expect(normalizeIntegerInput("1.0005")).toBe("10005");
    expect(formatIntegerInput("1.0000")).toBe("10.000");
  });

  it("supports signed inventory deltas and leaves invalid fractions for validation", () => {
    expect(formatIntegerInput("-2000", { allowNegative: true })).toBe("-2.000");
    expect(normalizeIntegerInput("-2.000", { allowNegative: true })).toBe("-2000");
    expect(formatIntegerInput("1.5")).toBe("1.5");
    expect(normalizeIntegerInput("1.5")).toBe("1.5");
    expect(formatIntegerInput("abc")).toBe("abc");
    expect(formatIntegerInput("0")).toBe("0");
    expect(formatIntegerInput("")).toBe("");
  });

  it("removes grouping cleanly when deleting a digit from a grouped value", () => {
    expect(
      normalizeIntegerInput("1.000.00", { inputType: "deleteContentBackward" }),
    ).toBe("100000");
    expect(formatIntegerInput("100000")).toBe("100.000");
    expect(normalizeIntegerInput("1.000.00", { inputType: "insertText" })).toBe("1.000.00");
  });
});

describe("decimal numeric input formatting", () => {
  it("groups thousands, uses a comma decimal mark, and emits a clean API decimal", () => {
    expect(formatDecimalInput("1000000")).toBe("1.000.000");
    expect(formatDecimalInput("1234567.5")).toBe("1.234.567,5");
    expect(formatDecimalInput("0.00")).toBe("0,00");
    expect(normalizeDecimalInput("1.234.567,5")).toBe("1234567.5");
    expect(normalizeDecimalInput("1.234.567,50")).toBe("1234567.50");
    expect(normalizeDecimalInput("1234.5")).toBe("1234.5");
  });

  it("handles an in-progress decimal and digits appended to a grouped number", () => {
    expect(formatDecimalInput("1000.")).toBe("1.000,");
    expect(normalizeDecimalInput("1.000,")).toBe("1000.");
    expect(formatDecimalInput("1.2345")).toBe("12.345");
    expect(normalizeDecimalInput("12.345")).toBe("12345");
    expect(formatDecimalInput("1.234.5")).toBe("1.234,5");
    expect(normalizeDecimalInput("1.234.5")).toBe("1234.5");
  });

  it("keeps invalid over-precision and non-numeric text intact for validation", () => {
    expect(formatDecimalInput("1,234")).toBe("1,234");
    expect(normalizeDecimalInput("1,234")).toBe("1,234");
    expect(formatDecimalInput("abc")).toBe("abc");
    expect(normalizeDecimalInput("abc")).toBe("abc");
    expect(formatDecimalInput("")).toBe("");
  });

  it("keeps the decimal comma while deleting grouped or fractional digits", () => {
    expect(
      normalizeDecimalInput("1.000.00", { inputType: "deleteContentBackward" }),
    ).toBe("100000");
    expect(
      normalizeDecimalInput("1.000,0", { inputType: "deleteContentBackward" }),
    ).toBe("1000.0");
    expect(
      normalizeDecimalInput("1.000,", { inputType: "deleteContentBackward" }),
    ).toBe("1000.");
    expect(normalizeDecimalInput("1.000,00", { inputType: "insertText" })).toBe("1000.00");
  });
});
