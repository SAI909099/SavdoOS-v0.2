/** Shared display-only formatters (server values remain authoritative). */

export function formatDateTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("uz-UZ", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatQuantity(value: string | number | undefined): string {
  const number = value === undefined ? 0 : typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(number)) return String(value);
  return number.toLocaleString("uz-UZ", { maximumFractionDigits: 3 });
}
