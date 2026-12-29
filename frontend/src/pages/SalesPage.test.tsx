import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { setAccessToken } from "../lib/session";
import { SaleDetailPage, SalesPage } from "./SalesPage";

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

const debtorSummary = {
  customer_id: "c1",
  name: "Ali Valiyev",
  phone: "+998901234567",
  sales_count: 2,
  outstanding: "100000.00",
  is_archived: false,
};

const clientSaleSummary = {
  customer_id: "c1",
  customer_name: "Ali Valiyev",
  customer_phone: "+998901234567",
  sales_count: 2,
  total_amount: "200000.00",
  paid_amount: "100000.00",
  refunded_amount: "0.00",
  outstanding: "100000.00",
  last_sale_at: "2026-12-17T10:00:00Z",
  last_sale_id: "s2",
};

const originalPayment = {
  id: "pay1",
  sale_id: "s1",
  sale_number: "S-00001",
  customer_name: "Ali Valiyev",
  operation_id: "00000000-0000-4000-8000-000000000001",
  amount: "5000.00",
  method: "cash",
  paid_at: "2026-12-17T10:00:00Z",
  reversal_of_id: null,
  is_reversal: false,
  reason: "",
  sale_outstanding: "7000.00",
  created_at: "2026-12-17T10:00:00Z",
};

const reversalPayment = {
  ...originalPayment,
  id: "pay2",
  amount: "5000.00",
  reversal_of_id: "pay1",
  is_reversal: true,
  reason: "Xato to'lov",
  sale_outstanding: "12000.00",
};

const saleDetail = {
  id: "s1",
  number: "S-00001",
  customer_id: "c1",
  customer_name: "Ali Valiyev",
  customer_phone: "+998901234567",
  created_by_name: "Kassir",
  sale_type: "retail",
  status: "completed",
  subtotal: "12000.00",
  line_discount_amount: "0.00",
  sale_discount_type: "none",
  sale_discount_value: "0.00",
  sale_discount_amount: "0.00",
  total_amount: "12000.00",
  paid_amount: "5000.00",
  refunded_amount: "0.00",
  outstanding: "7000.00",
  note: "",
  items: [
    {
      id: "i1",
      product_id: "p1",
      product_name: "Shakar 1kg",
      unit_name: "pachka",
      pack_size: 10,
      quantity: "1.000",
      unit_price: "12000.00",
      unit_cost: "9000.00",
      pricing_mode: "retail",
      gross_amount: "12000.00",
      discount_type: "none",
      discount_value: "0.00",
      discount_amount: "0.00",
      line_total: "12000.00",
      returned_quantity: "0.000",
      created_at: "2026-12-17T10:00:00Z",
    },
  ],
  payments: [originalPayment],
  returns: [],
  created_at: "2026-12-17T10:00:00Z",
};

const receipt = {
  shop: { name: "SavdoOS Demo" },
  number: "S-00001",
  status: "completed",
  sale_type: "retail",
  created_at: "2026-12-17T10:00:00Z",
  customer: { id: "c1", name: "Ali Valiyev", phone: "+998901234567" },
  cashier: "Kassir",
  items: [
    {
      product_name: "Shakar 1kg",
      unit_name: "pachka",
      pack_size: 10,
      quantity: "1.000",
      unit_price: "12000.00",
      pricing_mode: "retail",
      discount_amount: "0.00",
      line_total: "12000.00",
    },
  ],
  subtotal: "12000.00",
  line_discount_amount: "0.00",
  sale_discount_type: "none",
  sale_discount_value: "0.00",
  sale_discount_amount: "0.00",
  total_amount: "12000.00",
  paid_amount: "5000.00",
  refunded_amount: "0.00",
  outstanding: "7000.00",
  payments: [
    {
      id: "pay1",
      method: "cash",
      amount: "5000.00",
      paid_at: "2026-12-17T10:00:00Z",
      is_reversal: false,
      reversal_of_id: null,
    },
  ],
  note: "",
  footer: "Xaridingiz uchun rahmat!",
};

function renderAt(entry: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <MemoryRouter initialEntries={[entry]}>
      <QueryClientProvider client={client}>
        <Routes>
          <Route path="/sales" element={<SalesPage />} />
          <Route path="/sales/:saleId" element={<SaleDetailPage />} />
          <Route path="/customers/:customerId" element={<p>Mijoz tafsilotlari ochildi</p>} />
        </Routes>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("SalesPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessToken(null);
  });

  it("shows debtor totals on top and links customer names to customer details", async () => {
    setAccessToken("tok");
    const fetchMock = vi.fn(async (input: string | URL) => {
      const url = String(input);
      if (url === "/api/v1/customers/debtors") {
        return jsonResponse({ data: [debtorSummary] });
      }
      if (url.startsWith("/api/v1/sales/by-customer?")) {
        return jsonResponse({
          data: [clientSaleSummary],
          page: { next_cursor: null, has_more: false },
        });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderAt("/sales");

    expect(await screen.findByRole("link", { name: "Ali Valiyev" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Qarzdor mijozlar" })).toBeInTheDocument();
    expect(screen.getByText("100 000 so'm")).toBeInTheDocument();
    expect(screen.getAllByText(/2 ta sotuv/).length).toBeGreaterThanOrEqual(2);

    const clientCards = screen.getAllByRole("article");
    expect(clientCards).toHaveLength(1);
    const saleCard = clientCards[0] as HTMLElement;
    expect(within(saleCard).getByText(/2 ta sotuv/)).toBeInTheDocument();
    expect(within(saleCard).getByText(/Oxirgi xarid:/)).toBeInTheDocument();
    expect(within(saleCard).getByText("Jami: 200 000 so'm")).toBeInTheDocument();
    expect(within(saleCard).getByText("To'langan: 100 000 so'm")).toBeInTheDocument();
    expect(within(saleCard).getByText("Qarz: 100 000 so'm")).toBeInTheDocument();
    expect(within(saleCard).getByRole("link", { name: "Ali Valiyev" })).toHaveAttribute(
      "href",
      "/customers/c1",
    );
    expect(within(saleCard).getByRole("link", { name: "Mijoz sahifasi" })).toHaveAttribute(
      "href",
      "/customers/c1",
    );

    await userEvent.click(within(saleCard).getByRole("link", { name: "Ali Valiyev" }));
    expect(await screen.findByText("Mijoz tafsilotlari ochildi")).toBeInTheDocument();
  });

  it("filters sales by calendar dates and paginates with selectable page sizes", async () => {
    setAccessToken("tok");
    const firstSale = {
      ...clientSaleSummary,
      customer_id: "c1",
      customer_name: "Birinchi mijoz",
    };
    const secondSale = {
      ...clientSaleSummary,
      customer_id: "c2",
      customer_name: "Ikkinchi mijoz",
    };
    const requests: string[] = [];
    const fetchMock = vi.fn(async (input: string | URL) => {
      const url = String(input);
      if (url === "/api/v1/customers/debtors") {
        return jsonResponse({ data: [] });
      }
      if (url.startsWith("/api/v1/sales/by-customer?")) {
        requests.push(url);
        return jsonResponse(
          url.includes("cursor=next-2")
            ? { data: [secondSale], page: { next_cursor: null, has_more: false } }
            : { data: [firstSale], page: { next_cursor: "next-2", has_more: true } },
        );
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderAt("/sales");

    expect(await screen.findByText("Birinchi mijoz")).toBeInTheDocument();
    expect(screen.getByText("Qarzdor mijozlar yo'q")).toBeInTheDocument();
    const pageSize = screen.getByLabelText("Sahifada ko'rsatish");
    expect(pageSize).toHaveValue("20");
    expect(
      within(pageSize)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["10", "20", "30", "40", "50"]);
    expect(requests[0]).toBe("/api/v1/sales/by-customer?limit=20");
    expect(requests[0]).not.toContain("from=");
    expect(requests[0]).not.toContain("to=");
    expect(screen.getByRole("button", { name: "Oldingi" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Keyingi" })).toBeEnabled();

    await user.selectOptions(screen.getByLabelText("Sahifada ko'rsatish"), "10");
    await waitFor(() =>
      expect(
        requests.some((url) => url === "/api/v1/sales/by-customer?limit=10"),
      ).toBe(true),
    );
    expect(await screen.findByText("Birinchi mijoz")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Keyingi" }));
    expect(await screen.findByText("Ikkinchi mijoz")).toBeInTheDocument();
    expect(screen.queryByText("Birinchi mijoz")).not.toBeInTheDocument();
    expect(screen.getByText("Sahifa 2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Oldingi" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Keyingi" })).toBeDisabled();
    expect(requests.some((url) => url.includes("cursor=next-2"))).toBe(true);

    await user.click(screen.getByRole("button", { name: "Oldingi" }));
    expect(await screen.findByText("Birinchi mijoz")).toBeInTheDocument();
    expect(screen.getByText("Sahifa 1")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Keyingi" }));
    await screen.findByText("Ikkinchi mijoz");
    fireEvent.change(screen.getByLabelText("Boshlanish sanasi"), {
      target: { value: "2026-12-01" },
    });
    await waitFor(() =>
      expect(requests.some((url) => url.includes("from=2026-12-01"))).toBe(true),
    );
    fireEvent.change(screen.getByLabelText("Tugash sanasi"), {
      target: { value: "2026-12-17" },
    });
    await waitFor(() =>
      expect(
        requests.some(
          (url) =>
            url.includes("from=2026-12-01") &&
            url.includes("to=2026-12-17") &&
            url.includes("limit=10"),
        ),
      ).toBe(true),
    );
    expect(requests[requests.length - 1]).not.toContain("cursor=");
    expect(await screen.findByText("Birinchi mijoz")).toBeInTheDocument();
    expect(screen.getByText("Sahifa 1")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Filtrlarni tozalash" }));
    await waitFor(() => {
      expect(requests[requests.length - 1]).toBe("/api/v1/sales/by-customer?limit=10");
    });
    expect(screen.getByLabelText("Boshlanish sanasi")).toHaveValue("");
    expect(screen.getByLabelText("Tugash sanasi")).toHaveValue("");
  });

  it("shows sale detail, adds a payment with idempotency and opens the receipt", async () => {
    setAccessToken("tok");
    const paymentCalls: Array<{ url: string; init: RequestInit }> = [];
    const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/sales/s1/payments") && init?.method === "POST") {
        paymentCalls.push({ url, init });
        return jsonResponse(
          {
            data: {
              ...saleDetail,
              paid_amount: "12000.00",
              outstanding: "0.00",
              payments: [
                originalPayment,
                {
                  ...originalPayment,
                  id: "pay3",
                  operation_id: JSON.parse(String(init.body)).operation_id,
                  amount: "7000.00",
                },
              ],
              dedupe: false,
            },
          },
          201,
        );
      }
      if (url.endsWith("/api/v1/sales/s1/receipt")) {
        return jsonResponse({ data: receipt });
      }
      if (url.endsWith("/api/v1/sales/s1")) {
        return jsonResponse({ data: saleDetail });
      }
      throw new Error(`unexpected request: ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderAt("/sales/s1");

    expect(await screen.findByText("Shakar 1kg")).toBeInTheDocument();
    expect(screen.getByText("Ali Valiyev")).toBeInTheDocument();
    expect(screen.getByText("+998901234567")).toBeInTheDocument();
    const amountInput = screen.getByLabelText("To'lov summasi");
    expect(amountInput).toHaveValue("7.000,00");

    const paymentForm = amountInput.closest("form");
    expect(paymentForm).not.toBeNull();
    await user.click(
      within(paymentForm as HTMLElement).getByRole("button", { name: "To'lovni qo'shish" }),
    );

    await waitFor(() => expect(paymentCalls).toHaveLength(1));
    const call = paymentCalls[0]!;
    const headers = call.init.headers as Record<string, string>;
    const operationId = headers["Idempotency-Key"];
    expect(operationId).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i,
    );
    expect(JSON.parse(String(call.init.body))).toEqual({
      operation_id: operationId,
      method: "cash",
      amount: "7000.00",
    });

    await user.click(screen.getByRole("button", { name: "Kvitansiya" }));
    expect(await screen.findByText("SavdoOS Demo")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Kvitansiyani yopish" })).toBeInTheDocument();
  });

  it("reverses a payment with a required reason", async () => {
    setAccessToken("tok");
    const reverseCalls: Array<{ url: string; init: RequestInit }> = [];
    const detail = { ...saleDetail, payments: [originalPayment, reversalPayment] };
    const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/payments/pay1/reverse") && init?.method === "POST") {
        reverseCalls.push({ url, init });
        return jsonResponse({ data: reversalPayment }, 201);
      }
      if (url.endsWith("/api/v1/sales/s1")) {
        return jsonResponse({
          data: reverseCalls.length > 0 ? detail : saleDetail,
        });
      }
      throw new Error(`unexpected request: ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderAt("/sales/s1");

    await user.click(await screen.findByRole("button", { name: "Bekor qilish" }));
    const reasonInput = screen.getByLabelText("Bekor qilish sababi");
    await user.type(reasonInput, "Xato to'lov");
    await user.click(screen.getByRole("button", { name: "Bekor qilishni tasdiqlash" }));

    await waitFor(() => expect(reverseCalls).toHaveLength(1));
    expect(JSON.parse(String(reverseCalls[0]!.init.body))).toEqual({ reason: "Xato to'lov" });

    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Bekor qilish" })).not.toBeInTheDocument(),
    );
    expect(screen.getByText("Bekor qilingan")).toBeInTheDocument();
  });
});
