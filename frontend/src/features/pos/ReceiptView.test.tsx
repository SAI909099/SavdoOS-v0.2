import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Receipt } from "../../lib/api";
import { ReceiptView } from "./ReceiptView";

const receipt: Receipt = {
  shop: { name: "SavdoOS Demo" },
  number: "S-00002",
  status: "completed",
  sale_type: "mixed",
  created_at: "2026-12-17T10:00:00Z",
  customer: { id: "c1", name: "Ali Valiyev", phone: "+998901234567" },
  cashier: "Kassir",
  items: [
    {
      product_name: "Shakar 1kg",
      unit_name: "pachka",
      pack_size: 10,
      quantity: "2.000",
      unit_price: "12000.00",
      pricing_mode: "wholesale",
      discount_amount: "1000.00",
      line_total: "23000.00",
    },
  ],
  subtotal: "23000.00",
  line_discount_amount: "1000.00",
  sale_discount_type: "percent",
  sale_discount_value: "10.00",
  sale_discount_amount: "2300.00",
  total_amount: "20700.00",
  paid_amount: "5000.00",
  refunded_amount: "0.00",
  outstanding: "15700.00",
  payments: [
    {
      id: "pay1",
      method: "cash",
      amount: "10000.00",
      paid_at: "2026-12-17T10:00:00Z",
      is_reversal: true,
      reversal_of_id: "pay0",
    },
  ],
  note: "Ertaga to'laydi",
  footer: "Xaridingiz uchun rahmat!",
};

describe("ReceiptView", () => {
  it("renders store, items, discounts, totals, reversal badge and footer", () => {
    const printSpy = vi.fn();
    vi.stubGlobal("print", printSpy);

    render(<ReceiptView receipt={receipt} />);

    expect(screen.getByText("SavdoOS Demo")).toBeInTheDocument();
    expect(screen.getByText(/S-00002/)).toBeInTheDocument();
    expect(screen.getByText(/Ali Valiyev/)).toBeInTheDocument();
    expect(screen.getByText("Shakar 1kg")).toBeInTheDocument();
    expect(screen.getByText(/2 pachka × 12 000 so'm/)).toBeInTheDocument();
    expect(screen.getByText(/12 000 so'm/)).toBeInTheDocument();
    expect(screen.getByText("−1 000 so'm")).toBeInTheDocument();
    expect(screen.getByText("−2 300 so'm")).toBeInTheDocument();
    expect(screen.getByText("20 700 so'm")).toBeInTheDocument();
    expect(screen.getByText("Bekor qilingan")).toBeInTheDocument();
    expect(screen.getByText("Xaridingiz uchun rahmat!")).toBeInTheDocument();

    screen.getByRole("button", { name: "Chop etish" }).click();
    expect(printSpy).toHaveBeenCalledTimes(1);
  });
});
