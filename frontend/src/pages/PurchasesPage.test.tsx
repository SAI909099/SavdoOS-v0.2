import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Purchase, Supplier } from "../lib/api";
import { setAccessToken } from "../lib/session";
import { PurchasesPage } from "./PurchasesPage";

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

const product = {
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
  stock_quantity: "12.000",
  image: null,
  is_archived: false,
  price_tiers: [],
  created_at: "2026-12-16T10:00:00Z",
  updated_at: "2026-12-16T10:00:00Z",
};

const supplier: Supplier = {
  id: "s1",
  name: "Oloy",
  phone: "+998901112233",
};

function makePurchase(overrides: Partial<Purchase> = {}): Purchase {
  return {
    id: "pur1",
    number: "P-2026-000001",
    supplier: supplier.id,
    supplier_name: supplier.name,
    total_amount: "18000.00",
    paid_amount: "18000.00",
    outstanding: "0.00",
    note: "",
    cost_updated: false,
    items: [
      {
        id: "pi1",
        product: { id: product.id, name: product.name, pack_size: product.pack_size },
        product_name: product.name,
        pack_size: product.pack_size,
        quantity: "2.000",
        unit_cost: "9000.00",
        line_total: "18000.00",
      },
    ],
    payments: [
      {
        id: "pay1",
        amount: "18000.00",
        method: "cash",
        paid_at: "2026-12-18T10:00:00Z",
        created_at: "2026-12-18T10:00:00Z",
      },
    ],
    created_at: "2026-12-18T10:00:00Z",
    ...overrides,
  };
}

let purchasesPayload: Purchase[] = [];
let suppliersPayload: Supplier[] = [supplier];
const createPurchaseCalls: Array<{ url: string; init: RequestInit }> = [];
const paymentCalls: Array<{ url: string; init: RequestInit }> = [];

function buildFetchMock() {
  return vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    if (url.startsWith("/api/v1/suppliers")) {
      return jsonResponse({ data: suppliersPayload });
    }
    if (url.startsWith("/api/v1/products")) {
      return jsonResponse({
        data: [product],
        page: { next_cursor: null, has_more: false },
      });
    }
    if (
      url.startsWith("/api/v1/purchases/") &&
      url.endsWith("/payments") &&
      method === "POST"
    ) {
      paymentCalls.push({ url, init: init as RequestInit });
      const body = JSON.parse(String(init?.body)) as {
        operation_id: string;
        amount: string;
        method: Purchase["payments"][number]["method"];
      };
      return jsonResponse(
        {
          data: makePurchase({
            paid_amount: "13000.00",
            outstanding: "5000.00",
            payments: [
              ...makePurchase().payments,
              {
                id: "pay2",
                amount: body.amount,
                method: body.method,
                paid_at: "2026-12-18T11:00:00Z",
                created_at: "2026-12-18T11:00:00Z",
              },
            ],
          }),
        },
        201,
      );
    }
    if (url === "/api/v1/purchases" && method === "POST") {
      createPurchaseCalls.push({ url, init: init as RequestInit });
      return jsonResponse({ data: makePurchase() }, 201);
    }
    if (url.startsWith("/api/v1/purchases")) {
      return jsonResponse({ data: purchasesPayload });
    }
    throw new Error(`unexpected request: ${method} ${url}`);
  });
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <PurchasesPage />
    </QueryClientProvider>,
  );
}

describe("PurchasesPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessToken(null);
    purchasesPayload = [];
    suppliersPayload = [supplier];
    createPurchaseCalls.length = 0;
    paymentCalls.length = 0;
  });

  it("shows saved product cost and pack contents, prefills the agreed price and sends full payment by default", async () => {
    setAccessToken("tok");
    vi.stubGlobal("fetch", buildFetchMock());
    const user = userEvent.setup();

    renderPage();

    expect(
      await screen.findByRole("option", { name: /pachka hajmi: 10/ }),
    ).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Mahsulot"), "p1");

    expect(screen.getByText("Tannarx:")).toHaveTextContent(/9\D?000 so'm/);
    expect(screen.getByText("1 pachka ichida:")).toHaveTextContent(/10 dona/);
    expect(screen.queryByText(/Tannarxni yangilash/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Belgilanmasa/)).not.toBeInTheDocument();
    const unitCostInput = screen.getByLabelText("Kelish narxi (1 pachka)");
    expect(unitCostInput).toHaveValue("9.000,00");
    await user.clear(unitCostInput);
    await user.type(unitCostInput, "9000");
    expect(unitCostInput).toHaveValue("9.000");

    const quantityInput = screen.getByLabelText("Miqdor (pachka)");
    await user.clear(quantityInput);
    await user.type(quantityInput, "1.5");
    await user.click(screen.getByRole("button", { name: "Xaridni saqlash" }));

    expect(
      await screen.findByText("Miqdor musbat butun pachka bo'lishi kerak"),
    ).toBeInTheDocument();
    expect(createPurchaseCalls).toHaveLength(0);

    await user.clear(quantityInput);
    await user.type(quantityInput, "2");
    await user.click(screen.getByRole("button", { name: "Xaridni saqlash" }));

    await waitFor(() => expect(createPurchaseCalls).toHaveLength(1));
    const body = JSON.parse(String(createPurchaseCalls[0]!.init.body));
    expect(body.items).toEqual([
      { product_id: "p1", quantity: "2", unit_cost: "9000" },
    ]);
    expect(body.paid_amount).toBe("18000.00");
    expect(body.payment_method).toBe("cash");
    expect(body.update_cost).toBe(false);
  });

  it("validates a partial payment and sends the paid amount and payment method", async () => {
    setAccessToken("tok");
    vi.stubGlobal("fetch", buildFetchMock());
    const user = userEvent.setup();

    renderPage();
    await screen.findByRole("option", { name: /pachka hajmi: 10/ });
    await user.selectOptions(screen.getByLabelText("Mahsulot"), "p1");
    const quantityInput = screen.getByLabelText("Miqdor (pachka)");
    await user.clear(quantityInput);
    await user.type(quantityInput, "2");

    await user.click(screen.getByRole("checkbox", { name: /To'liq to'landi/ }));
    const paidAmountInput = screen.getByLabelText("Hozir to'langan summa");
    await user.clear(paidAmountInput);
    await user.type(paidAmountInput, "5000");
    expect(screen.getByText(/Qarz:\s*13\D?000 so'm/)).toBeInTheDocument();
    expect(
      screen.getByText(/Qarzga xarid uchun yetkazib beruvchini tanlang/),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Xaridni saqlash" }));
    expect(
      await screen.findAllByText("Qarzga xarid uchun yetkazib beruvchini tanlang"),
    ).not.toHaveLength(0);
    expect(createPurchaseCalls).toHaveLength(0);

    await user.selectOptions(screen.getByLabelText("Yetkazib beruvchi"), "s1");
    await user.selectOptions(screen.getByLabelText("To'lov usuli"), "transfer");
    await user.click(screen.getByRole("button", { name: "Xaridni saqlash" }));

    await waitFor(() => expect(createPurchaseCalls).toHaveLength(1));
    const body = JSON.parse(String(createPurchaseCalls[0]!.init.body));
    expect(body.supplier_id).toBe("s1");
    expect(body.paid_amount).toBe("5000.00");
    expect(body.payment_method).toBe("transfer");
  });

  it("keeps purchase history closed by default and records a later supplier payment", async () => {
    setAccessToken("tok");
    purchasesPayload = [
      makePurchase({
        paid_amount: "9000.00",
        outstanding: "9000.00",
        payments: [
          {
            id: "pay1",
            amount: "9000.00",
            method: "cash",
            paid_at: "2026-12-18T10:00:00Z",
            created_at: "2026-12-18T10:00:00Z",
          },
        ],
      }),
    ];
    vi.stubGlobal("fetch", buildFetchMock());
    const user = userEvent.setup();

    renderPage();
    await screen.findByRole("option", { name: /pachka hajmi: 10/ });

    const historyTitle = screen.getByText("Xarid tarixi");
    const history = historyTitle.closest("details");
    expect(history).not.toBeNull();
    expect(history).not.toHaveAttribute("open");
    expect(within(history as HTMLElement).getByText(/P-2026-000001/)).toBeInTheDocument();

    await user.click(historyTitle);
    expect(history).toHaveAttribute("open");
    expect(screen.getByText(/1 pachka ichida:\s*10 dona/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "To'lov kiritish" }));
    const paymentCard = screen.getByRole("article");
    const amountInput = screen.getByLabelText("To'lov summasi");
    expect(amountInput).toHaveValue("9.000,00");
    await user.clear(amountInput);
    await user.type(amountInput, "4000");
    await user.selectOptions(within(paymentCard).getByLabelText("To'lov usuli"), "card");
    await user.click(screen.getByRole("button", { name: "To'lovni saqlash" }));

    await waitFor(() => expect(paymentCalls).toHaveLength(1));
    const call = paymentCalls[0]!;
    expect(call.url).toBe("/api/v1/purchases/pur1/payments");
    expect(call.init.method).toBe("POST");
    const body = JSON.parse(String(call.init.body));
    expect(body.amount).toBe("4000");
    expect(body.method).toBe("card");
    const headers = call.init.headers as Record<string, string>;
    expect(headers["Idempotency-Key"]).toBe(body.operation_id);
    expect(body.operation_id).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i,
    );
  });
});
