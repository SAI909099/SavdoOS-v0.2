export type TopSort = "quantity" | "revenue";

export type PaymentKey = "cash" | "card" | "debt";

export interface PaymentShare {
  key: PaymentKey;
  value: number;
  percent: number;
  width: number;
}

const PAYMENT_ORDER: PaymentKey[] = ["cash", "card", "debt"];

function nonNegative(value: number): number {
  return Number.isFinite(value) && value > 0 ? value : 0;
}

/** Percentage pills are rounded independently; widths keep the stacked bar exact. */
export function paymentShares(values: Record<PaymentKey, number>): PaymentShare[] {
  const safe = {
    cash: nonNegative(values.cash),
    card: nonNegative(values.card),
    debt: nonNegative(values.debt),
  };
  const total = safe.cash + safe.card + safe.debt;
  return PAYMENT_ORDER.map((key) => ({
    key,
    value: safe[key],
    percent: total > 0 ? Math.round((safe[key] / total) * 100) : 0,
    width: total > 0 ? (safe[key] / total) * 100 : 0,
  }));
}

export function clampPercent(value: string | number): number {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return 0;
  return Math.min(100, Math.max(0, numeric));
}

function chartDateParts(value: string): [number, number, number] | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  return [year, month, day];
}

/**
 * Uses `dd.mm` for sparse charts and the day number for dense charts, so every
 * returned bucket keeps a readable label even when all 14 bars are present.
 */
export function formatChartAxisDate(value: string, compact: boolean): string {
  const parts = chartDateParts(value);
  if (!parts) return value;
  const [, month, day] = parts;
  if (compact) return String(day);
  return `${String(day).padStart(2, "0")}.${String(month).padStart(2, "0")}`;
}

export function formatChartTooltipDate(value: string): string {
  const parts = chartDateParts(value);
  if (!parts) return value;
  const [year, month, day] = parts;
  return `${String(day).padStart(2, "0")}.${String(month).padStart(2, "0")}.${year}`;
}
