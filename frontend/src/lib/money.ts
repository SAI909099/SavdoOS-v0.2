/**
 * Display-only money helpers.
 *
 * Authoritative totals are computed by the backend and arrive as decimal strings
 * (docs/API.md §1). Converting to `number` here is safe because it only affects
 * rendering — never arithmetic that is sent back to the server.
 */
const decimal = new Intl.NumberFormat("uz-UZ", {
  maximumFractionDigits: 0,
  minimumFractionDigits: 0,
});

export function formatUzs(amount: string | number): string {
  const value = typeof amount === "string" ? Number(amount) : amount;
  if (!Number.isFinite(value)) return "—";
  return `${decimal.format(value)} so'm`;
}
