/**
 * Display-only cart preview arithmetic in integer so'm/cents using BigInt.
 *
 * The backend remains authoritative (BR-MON-06): these helpers only render a
 * live preview before submit, mirroring sales/pricing.py rules:
 * - money rounded half-up to 2 decimals, quantities in whole packs (pachka);
 * - discount = round_half_up(base * pct / 100), never above base;
 * - tier pricing is per line on the line quantity, fallback to wholesale;
 * - sale discount is applied after line discounts.
 */
import type { DiscountType, PricingMode, Product } from "./api";

const MONEY_RE = /^(\d+)(?:\.(\d{1,2}))?$/;
const WHOLE_QUANTITY_RE = /^\d+$/;
const WHOLE_DELTA_RE = /^-?\d+$/;
const MAX_QUANTITY_MILLI = 1_000_000_000n;
const HUNDRED_PERCENT = 10_000n;

export type PreviewError =
  | "invalid_quantity"
  | "insufficient_stock"
  | "price_missing"
  | "invalid_discount"
  | "discount_too_big"
  | "invalid_sale_discount"
  | "sale_discount_too_big";

export interface CartLineInput {
  product: Product;
  quantity: string;
  pricingMode: PricingMode;
  customPrice: string;
  discountType: DiscountType;
  discountValue: string;
  availableStock?: string;
}

export interface LinePreview {
  unitPriceCents: bigint | null;
  resolvedMode: PricingMode | null;
  grossCents: bigint | null;
  discountAmountCents: bigint | null;
  lineTotalCents: bigint | null;
  error: PreviewError | null;
}

export interface CartPreview {
  lines: LinePreview[];
  subtotalCents: bigint | null;
  saleDiscountCents: bigint | null;
  totalCents: bigint | null;
  error: PreviewError | null;
}

function parseScaled(raw: string, scale: number): bigint | null {
  const match = MONEY_RE.exec(raw.trim());
  if (!match) return null;
  const whole = BigInt(match[1] ?? "0");
  const frac = ((match[2] ?? "") + "0".repeat(scale)).slice(0, scale);
  return whole * 10n ** BigInt(scale) + BigInt(frac || "0");
}

export function parseMoneyToCents(raw: string): bigint | null {
  return parseScaled(raw, 2);
}

export function parseQuantityToMilli(raw: string): bigint | null {
  const trimmed = raw.trim();
  if (!WHOLE_QUANTITY_RE.test(trimmed)) return null;
  return BigInt(trimmed) * 1000n;
}

export function parseStockToMilli(raw: string | null | undefined): bigint | null {
  if (raw === null || raw === undefined) return null;
  const match = /^(\d+)(?:\.(\d{1,3}))?$/.exec(raw.trim());
  if (!match) return null;
  const fraction = ((match[2] ?? "") + "000").slice(0, 3);
  return BigInt(match[1] ?? "0") * 1000n + BigInt(fraction);
}

export function isQuantityOverStock(
  quantityRaw: string,
  stockRaw: string | null | undefined,
): boolean {
  const quantityMilli = parseQuantityToMilli(quantityRaw);
  const stockMilli = parseStockToMilli(stockRaw);
  return quantityMilli !== null && stockMilli !== null && quantityMilli > stockMilli;
}

export function isWholePackQuantity(raw: string): boolean {
  const trimmed = raw.trim();
  if (!WHOLE_QUANTITY_RE.test(trimmed)) return false;
  const value = BigInt(trimmed) * 1000n;
  return value > 0n && value <= MAX_QUANTITY_MILLI;
}

export function isWholePackDelta(raw: string): boolean {
  const trimmed = raw.trim();
  if (!WHOLE_DELTA_RE.test(trimmed)) return false;
  const absolute = BigInt(trimmed.replace("-", "")) * 1000n;
  return absolute > 0n && absolute <= MAX_QUANTITY_MILLI;
}

function roundHalfUpDiv(numerator: bigint, denominator: bigint): bigint {
  return (numerator * 2n + denominator) / (denominator * 2n);
}

export function formatCents(cents: bigint): string {
  const negative = cents < 0n;
  const absolute = negative ? -cents : cents;
  const whole = absolute / 100n;
  const fraction = (absolute % 100n).toString().padStart(2, "0");
  return `${negative ? "-" : ""}${whole}.${fraction}`;
}

interface ResolvedPrice {
  unitPriceCents: bigint | null;
  resolvedMode: PricingMode | null;
  error: PreviewError | null;
}

function priceOf(raw: string): bigint | null {
  const cents = parseMoneyToCents(raw);
  return cents !== null && cents > 0n ? cents : null;
}

export function resolvePreviewPrice(
  product: Product,
  quantityMilli: bigint,
  mode: PricingMode,
  customPriceRaw: string,
): ResolvedPrice {
  if (mode === "custom") {
    const cents = parseMoneyToCents(customPriceRaw);
    if (cents === null) {
      return { unitPriceCents: null, resolvedMode: "custom", error: "price_missing" };
    }
    return { unitPriceCents: cents, resolvedMode: "custom", error: null };
  }

  if (mode === "tier") {
    const eligible = product.price_tiers.filter(
      (tier) => BigInt(Math.trunc(tier.min_quantity)) * 1000n <= quantityMilli,
    );
    const best = eligible.reduce<(typeof eligible)[number] | null>(
      (current, tier) =>
        current === null || tier.min_quantity > current.min_quantity ? tier : current,
      null,
    );
    if (best) {
      const cents = priceOf(best.price);
      if (cents === null) {
        return { unitPriceCents: null, resolvedMode: "tier", error: "price_missing" };
      }
      return { unitPriceCents: cents, resolvedMode: "tier", error: null };
    }
    const fallback = priceOf(product.wholesale_price);
    if (fallback === null) {
      return { unitPriceCents: null, resolvedMode: null, error: "price_missing" };
    }
    return { unitPriceCents: fallback, resolvedMode: "wholesale", error: null };
  }

  if (mode === "wholesale") {
    const cents = priceOf(product.wholesale_price);
    if (cents === null) {
      return { unitPriceCents: null, resolvedMode: "wholesale", error: "price_missing" };
    }
    return { unitPriceCents: cents, resolvedMode: "wholesale", error: null };
  }

  const cents = priceOf(product.retail_price);
  if (cents === null) {
    return { unitPriceCents: null, resolvedMode: "retail", error: "price_missing" };
  }
  return { unitPriceCents: cents, resolvedMode: "retail", error: null };
}

export function previewLine(input: CartLineInput): LinePreview {
  const empty: LinePreview = {
    unitPriceCents: null,
    resolvedMode: null,
    grossCents: null,
    discountAmountCents: null,
    lineTotalCents: null,
    error: null,
  };

  const quantityMilli = parseQuantityToMilli(input.quantity);
  if (
    quantityMilli === null ||
    quantityMilli <= 0n ||
    quantityMilli > MAX_QUANTITY_MILLI
  ) {
    return { ...empty, error: "invalid_quantity" };
  }

  const availableStockMilli = parseStockToMilli(
    input.availableStock ?? input.product.stock_quantity,
  );
  if (availableStockMilli !== null && quantityMilli > availableStockMilli) {
    return { ...empty, error: "insufficient_stock" };
  }

  const price = resolvePreviewPrice(
    input.product,
    quantityMilli,
    input.pricingMode,
    input.customPrice,
  );
  if (price.error !== null || price.unitPriceCents === null) {
    return { ...empty, ...price, error: price.error ?? "price_missing" };
  }

  const grossCents = roundHalfUpDiv(quantityMilli * price.unitPriceCents, 1000n);

  let discountAmountCents = 0n;
  if (input.discountType === "amount") {
    const amount = parseMoneyToCents(input.discountValue);
    if (amount === null) {
      return { ...empty, ...price, grossCents, error: "invalid_discount" };
    }
    if (amount > grossCents) {
      return { ...empty, ...price, grossCents, error: "discount_too_big" };
    }
    discountAmountCents = amount;
  } else if (input.discountType === "percent") {
    const percent = parseMoneyToCents(input.discountValue);
    if (percent === null || percent > HUNDRED_PERCENT) {
      return { ...empty, ...price, grossCents, error: "invalid_discount" };
    }
    discountAmountCents = roundHalfUpDiv(grossCents * percent, HUNDRED_PERCENT);
  }

  return {
    unitPriceCents: price.unitPriceCents,
    resolvedMode: price.resolvedMode,
    grossCents,
    discountAmountCents,
    lineTotalCents: grossCents - discountAmountCents,
    error: null,
  };
}

export function previewCart(
  inputs: CartLineInput[],
  saleDiscountType: DiscountType,
  saleDiscountValue: string,
): CartPreview {
  const lines = inputs.map(previewLine);
  const firstError = lines.find((line) => line.error !== null)?.error ?? null;
  if (firstError !== null) {
    return {
      lines,
      subtotalCents: null,
      saleDiscountCents: null,
      totalCents: null,
      error: firstError,
    };
  }

  const subtotalCents = lines.reduce(
    (sum, line) => sum + (line.lineTotalCents ?? 0n),
    0n,
  );

  let saleDiscountCents = 0n;
  if (saleDiscountType === "amount") {
    const amount = parseMoneyToCents(saleDiscountValue);
    if (amount === null) {
      return {
        lines,
        subtotalCents,
        saleDiscountCents: null,
        totalCents: null,
        error: "invalid_sale_discount",
      };
    }
    if (amount > subtotalCents) {
      return {
        lines,
        subtotalCents,
        saleDiscountCents: null,
        totalCents: null,
        error: "sale_discount_too_big",
      };
    }
    saleDiscountCents = amount;
  } else if (saleDiscountType === "percent") {
    const percent = parseMoneyToCents(saleDiscountValue);
    if (percent === null || percent > HUNDRED_PERCENT) {
      return {
        lines,
        subtotalCents,
        saleDiscountCents: null,
        totalCents: null,
        error: "invalid_sale_discount",
      };
    }
    saleDiscountCents = roundHalfUpDiv(subtotalCents * percent, HUNDRED_PERCENT);
  }

  return {
    lines,
    subtotalCents,
    saleDiscountCents,
    totalCents: subtotalCents - saleDiscountCents,
    error: null,
  };
}

export function incrementQuantity(raw: string): string {
  const trimmed = raw.trim();
  if (!WHOLE_QUANTITY_RE.test(trimmed) || BigInt(trimmed) <= 0n) return "1";
  return String(BigInt(trimmed) + 1n);
}
