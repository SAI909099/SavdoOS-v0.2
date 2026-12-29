const INTEGER_RE = /^\d+$/;
const GROUPED_INTEGER_RE = /^\d{1,3}(?:\.\d{3})+$/;
const APPENDED_GROUPED_INTEGER_RE = /^\d{1,3}(?:\.\d{3})+[0-9]+$/;
const DECIMAL_INPUT_RE = /^[\d.,]+$/;

function groupDigits(digits: string): string {
  const normalized = digits.replace(/^0+(?=\d)/, "");
  return normalized.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

function splitSign(raw: string, allowNegative: boolean): { sign: string; body: string } {
  if (!allowNegative || !raw.startsWith("-")) return { sign: "", body: raw };
  return { sign: "-", body: raw.slice(1) };
}

/**
 * Convert an integer input display value ("1.000.000") to its API form ("1000000").
 * Invalid intermediates (for example "1.5" in a whole-pack field) are returned as typed
 * so the existing validation can still reject them.
 */
export function normalizeIntegerInput(
  raw: string,
  options: { allowNegative?: boolean; inputType?: string } = {},
): string {
  const trimmed = raw.trim();
  if (trimmed === "") return "";
  const allowNegative = options.allowNegative ?? false;
  const { sign, body } = splitSign(trimmed, allowNegative);
  if (sign === "" && trimmed.startsWith("-")) return trimmed;
  if (body === "") return trimmed;
  const deleting = options.inputType?.startsWith("delete") ?? false;
  if (deleting && /^[\d.]+$/.test(body)) return `${sign}${body.replaceAll(".", "")}`;
  if (INTEGER_RE.test(body)) return `${sign}${body.replace(/^0+(?=\d)/, "")}`;
  if (GROUPED_INTEGER_RE.test(body) || APPENDED_GROUPED_INTEGER_RE.test(body)) {
    return `${sign}${body.replaceAll(".", "")}`;
  }
  return trimmed;
}

export function formatIntegerInput(
  raw: string,
  options: { allowNegative?: boolean } = {},
): string {
  const normalized = normalizeIntegerInput(raw, options);
  if (normalized === "") return "";
  const sign = normalized.startsWith("-") ? "-" : "";
  const body = sign ? normalized.slice(1) : normalized;
  if (!INTEGER_RE.test(body)) return raw;
  return `${sign}${groupDigits(body)}`;
}

interface DecimalParts {
  integerDigits: string;
  fractionDigits: string;
  hasDecimal: boolean;
}

function parseDecimalDisplay(raw: string): DecimalParts | null {
  const trimmed = raw.trim();
  if (trimmed === "") return { integerDigits: "", fractionDigits: "", hasDecimal: false };
  if (!DECIMAL_INPUT_RE.test(trimmed)) return null;

  let integerRaw = trimmed;
  let fractionRaw = "";
  let hasDecimal = false;
  const commaIndex = trimmed.indexOf(",");
  if (commaIndex >= 0) {
    hasDecimal = true;
    integerRaw = trimmed.slice(0, commaIndex);
    fractionRaw = trimmed.slice(commaIndex + 1);
    if (fractionRaw.includes(",") || fractionRaw.includes(".")) return null;
  } else {
    const lastDot = trimmed.lastIndexOf(".");
    if (lastDot >= 0) {
      const before = trimmed.slice(0, lastDot);
      const after = trimmed.slice(lastDot + 1);
      // A trailing dot or one/two trailing digits is a decimal point. Three or more
      // digits mean the dots are thousands separators ("1.000" / "12.345").
      if ((after === "" || after.length <= 2) && (before === "" || /^\d[\d.]*$/.test(before))) {
        hasDecimal = true;
        integerRaw = before;
        fractionRaw = after;
      }
    }
  }

  const integerDigits = integerRaw.replaceAll(".", "");
  if (!/^\d*$/.test(integerDigits)) return null;
  if (!/^\d*$/.test(fractionRaw)) return null;
  if (integerDigits === "" && fractionRaw === "") {
    return { integerDigits: "0", fractionDigits: "", hasDecimal: true };
  }
  return { integerDigits, fractionDigits: fractionRaw, hasDecimal };
}

/**
 * Normalize a displayed decimal ("1.234.567,50") to the API form ("1234567.50").
 * Inputs with more than two decimal places remain invalid, exactly as before.
 */
export function normalizeDecimalInput(
  raw: string,
  options: { inputType?: string } = {},
): string {
  const trimmed = raw.trim();
  if (trimmed === "") return "";
  const deleting = options.inputType?.startsWith("delete") ?? false;
  // The display uses a comma for decimals, so dots are thousands separators.
  // When deleting a character from grouped digits, remove the grouping dots
  // before deciding whether the last dot was a decimal point.
  if (deleting && !trimmed.includes(",") && /^[\d.]+$/.test(trimmed)) {
    return trimmed.replaceAll(".", "");
  }
  const parts = parseDecimalDisplay(trimmed);
  if (!parts || parts.fractionDigits.length > 2) return trimmed;
  const integerDigits = parts.integerDigits === "" ? "0" : parts.integerDigits;
  const integer = integerDigits.replace(/^0+(?=\d)/, "");
  if (!parts.hasDecimal) return integer;
  return `${integer}.${parts.fractionDigits}`;
}

/**
 * Display a canonical decimal with dot-grouped thousands and a comma decimal mark.
 * Examples: "1234567" -> "1.234.567", "1234.5" -> "1.234,5", "0.00" -> "0,00".
 */
export function formatDecimalInput(raw: string): string {
  const trimmed = raw.trim();
  if (trimmed === "") return "";
  const parts = parseDecimalDisplay(trimmed);
  if (!parts || parts.fractionDigits.length > 2) return raw;
  if (parts.integerDigits === "" && !parts.hasDecimal) return raw;
  const integer = groupDigits(parts.integerDigits === "" ? "0" : parts.integerDigits);
  return parts.hasDecimal ? `${integer},${parts.fractionDigits}` : integer;
}
