import { describe, expect, it } from "vitest";

import type { Product } from "./api";
import {
  formatCents,
  incrementQuantity,
  isQuantityOverStock,
  isWholePackDelta,
  isWholePackQuantity,
  parseMoneyToCents,
  parseStockToMilli,
  previewCart,
  previewLine,
  type CartLineInput,
} from "./sale-math";

const baseProduct: Product = {
  id: "p1",
  name: "Shakar 1kg",
  sku: "SH-001",
  barcode: "4780000000011",
  category: null,
  cost_price: "9000.00",
  retail_price: "12000.00",
  wholesale_price: "11000.00",
  min_stock: "5.000",
  pack_size: 10,
  stock_quantity: "10.000",
  image: null,
  is_archived: false,
  price_tiers: [{ id: "t1", min_quantity: 10, price: "10500.00" }],
  created_at: "2026-12-16T10:00:00Z",
  updated_at: "2026-12-16T10:00:00Z",
};

function line(overrides: Partial<CartLineInput> = {}): CartLineInput {
  return {
    product: baseProduct,
    quantity: "1",
    pricingMode: "retail",
    customPrice: "",
    discountType: "none",
    discountValue: "",
    ...overrides,
  };
}

describe("sale-math parsing and formatting", () => {
  it("parses money with up to two decimals", () => {
    expect(parseMoneyToCents("12000")).toBe(1200000n);
    expect(parseMoneyToCents("12000.5")).toBe(1200050n);
    expect(parseMoneyToCents("12000.55")).toBe(1200055n);
    expect(parseMoneyToCents("-1")).toBeNull();
    expect(parseMoneyToCents("1.234")).toBeNull();
    expect(parseMoneyToCents("abc")).toBeNull();
  });

  it("formats cents as a decimal string", () => {
    expect(formatCents(1200000n)).toBe("12000.00");
    expect(formatCents(5n)).toBe("0.05");
    expect(formatCents(-150n)).toBe("-1.50");
  });

  it("increments quantities by one whole pack", () => {
    expect(incrementQuantity("1")).toBe("2");
    expect(incrementQuantity("12")).toBe("13");
    expect(incrementQuantity("1.5")).toBe("1");
    expect(incrementQuantity("0")).toBe("1");
    expect(incrementQuantity("")).toBe("1");
  });

  it("parses stock quantities and compares them with whole-pack quantities", () => {
    expect(parseStockToMilli("10.000")).toBe(10000n);
    expect(parseStockToMilli("0.000")).toBe(0n);
    expect(parseStockToMilli("2.5")).toBe(2500n);
    expect(parseStockToMilli("abc")).toBeNull();
    expect(parseStockToMilli(undefined)).toBeNull();

    expect(isQuantityOverStock("10", "10.000")).toBe(false);
    expect(isQuantityOverStock("11", "10.000")).toBe(true);
    expect(isQuantityOverStock("1", "0.000")).toBe(true);
    expect(isQuantityOverStock("1.5", "10.000")).toBe(false);
  });

  it("recognises whole pack quantities and non-zero whole deltas", () => {
    expect(isWholePackQuantity("1")).toBe(true);
    expect(isWholePackQuantity("12")).toBe(true);
    expect(isWholePackQuantity("0")).toBe(false);
    expect(isWholePackQuantity("0.5")).toBe(false);
    expect(isWholePackQuantity("-1")).toBe(false);
    expect(isWholePackQuantity("abc")).toBe(false);

    expect(isWholePackDelta("-2")).toBe(true);
    expect(isWholePackDelta("3")).toBe(true);
    expect(isWholePackDelta("0")).toBe(false);
    expect(isWholePackDelta("1.5")).toBe(false);
    expect(isWholePackDelta("-2.5")).toBe(false);
    expect(isWholePackDelta("")).toBe(false);
  });
});

describe("previewLine pricing", () => {
  it("resolves retail, wholesale, tier and custom prices", () => {
    expect(previewLine(line()).unitPriceCents).toBe(1200000n);
    expect(previewLine(line({ pricingMode: "wholesale" })).unitPriceCents).toBe(1100000n);
    expect(previewLine(line({ pricingMode: "tier", quantity: "10" })).unitPriceCents).toBe(
      1050000n,
    );
    expect(previewLine(line({ pricingMode: "tier", quantity: "9" })).unitPriceCents).toBe(
      1100000n,
    );
    expect(
      previewLine(line({ pricingMode: "custom", customPrice: "9500" })).unitPriceCents,
    ).toBe(950000n);
  });

  it("rejects fractional, zero and non-numeric pack quantities", () => {
    for (const quantity of ["0.5", "1.5", "2.333", "0.000", "0", "-1", "abc", ""]) {
      const preview = previewLine(line({ quantity }));
      expect(preview.error).toBe("invalid_quantity");
      expect(preview.lineTotalCents).toBeNull();
    }
  });

  it("accepts the exact available stock and rejects one more pack", () => {
    const exact = previewLine(line({ quantity: "10", availableStock: "10.000" }));
    expect(exact.error).toBeNull();
    expect(exact.lineTotalCents).toBe(12000000n);

    const over = previewLine(line({ quantity: "11", availableStock: "10.000" }));
    expect(over.error).toBe("insufficient_stock");
    expect(over.lineTotalCents).toBeNull();
  });

  it("falls back to the product's stock quantity when no stock override is passed", () => {
    expect(previewLine(line({ quantity: "10" })).error).toBeNull();
    expect(previewLine(line({ quantity: "11" })).error).toBe("insufficient_stock");
  });

  it("applies percent and amount line discounts with half-up rounding", () => {
    const percent = previewLine(line({ discountType: "percent", discountValue: "12.5" }));
    expect(percent.discountAmountCents).toBe(150000n);
    expect(percent.lineTotalCents).toBe(1050000n);

    const amount = previewLine(line({ discountType: "amount", discountValue: "500.50" }));
    expect(amount.discountAmountCents).toBe(50050n);
    expect(amount.lineTotalCents).toBe(1149950n);
  });

  it("reports validation errors", () => {
    expect(previewLine(line({ quantity: "0" })).error).toBe("invalid_quantity");
    expect(previewLine(line({ product: { ...baseProduct, retail_price: "0.00" } })).error).toBe(
      "price_missing",
    );
    expect(previewLine(line({ pricingMode: "tier", quantity: "1" })).resolvedMode).toBe(
      "wholesale",
    );
    const missingTier = previewLine(
      line({
        product: { ...baseProduct, wholesale_price: "0.00" },
        pricingMode: "tier",
      }),
    );
    expect(missingTier.error).toBe("price_missing");
    expect(
      previewLine(line({ discountType: "percent", discountValue: "101" })).error,
    ).toBe("invalid_discount");
    expect(
      previewLine(line({ discountType: "amount", discountValue: "12000.01" })).error,
    ).toBe("discount_too_big");
  });
});

describe("previewCart totals", () => {
  it("sums line totals and applies sale discount after line discounts", () => {
    const preview = previewCart(
      [
        line(),
        line({
          quantity: "2",
          pricingMode: "wholesale",
          discountType: "amount",
          discountValue: "1000",
        }),
      ],
      "percent",
      "10",
    );
    expect(preview.error).toBeNull();
    // line 1: 12000, line 2: 22000 - 1000 = 21000 => subtotal 33000; 10% = 3300.
    expect(preview.subtotalCents).toBe(3300000n);
    expect(preview.saleDiscountCents).toBe(330000n);
    expect(preview.totalCents).toBe(2970000n);
  });

  it("flags sale discount errors", () => {
    expect(previewCart([line()], "percent", "150").error).toBe("invalid_sale_discount");
    expect(previewCart([line()], "amount", "12000.01").error).toBe("sale_discount_too_big");
    expect(previewCart([line()], "amount", "abc").error).toBe("invalid_sale_discount");
  });

  it("blocks the whole cart when a line exceeds available stock", () => {
    const preview = previewCart(
      [line({ quantity: "2" }), line({ quantity: "11", availableStock: "10.000" })],
      "none",
      "",
    );
    expect(preview.error).toBe("insufficient_stock");
    expect(preview.lines[1]?.error).toBe("insufficient_stock");
    expect(preview.totalCents).toBeNull();
  });

  it("returns an empty preview for an empty cart", () => {
    const preview = previewCart([], "none", "");
    expect(preview.error).toBeNull();
    expect(preview.subtotalCents).toBe(0n);
    expect(preview.totalCents).toBe(0n);
  });
});
