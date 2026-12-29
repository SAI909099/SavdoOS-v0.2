import type { InputHTMLAttributes } from "react";

import {
  formatDecimalInput,
  formatIntegerInput,
  normalizeDecimalInput,
  normalizeIntegerInput,
} from "../lib/numeric-input";

type NumericInputProps = Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "type" | "value" | "onChange" | "inputMode"
> & {
  value: string;
  onValueChange: (value: string) => void;
  kind?: "integer" | "decimal";
  allowNegative?: boolean;
  inputMode?: InputHTMLAttributes<HTMLInputElement>["inputMode"];
};

/**
 * Text input that automatically groups thousands while keeping the parent's value
 * in canonical API format. Integers use dots as group separators; decimals show
 * grouped thousands with a comma decimal mark (e.g. 1.234.567,50).
 */
export function NumericInput({
  value,
  onValueChange,
  kind = "integer",
  allowNegative = false,
  inputMode,
  ...props
}: NumericInputProps) {
  const displayValue =
    kind === "decimal"
      ? formatDecimalInput(value)
      : formatIntegerInput(value, { allowNegative });

  return (
    <input
      {...props}
      type="text"
      inputMode={inputMode ?? (kind === "decimal" ? "decimal" : "numeric")}
      value={displayValue}
      onChange={(event) => {
        const raw = event.target.value;
        const inputType = (event.nativeEvent as InputEvent).inputType;
        onValueChange(
          kind === "decimal"
            ? normalizeDecimalInput(raw, { inputType })
            : normalizeIntegerInput(raw, { allowNegative, inputType }),
        );
      }}
    />
  );
}
