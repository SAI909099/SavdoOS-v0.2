import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { setAccessToken } from "../lib/session";
import { AccountingPage } from "./AccountingPage";

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

function localToday(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

const summary = {
  from: null,
  to: null,
  generated_at: "2026-12-19T10:00:00Z",
  metrics: {
    sales_count: 2,
    customers_count: 1,
    revenue_gross: "11000.00",
    refunds: "0.00",
    revenue_net: "11000.00",
    cogs: "6500.00",
    gross_profit: "4500.00",
    cost_coverage_pct: "100.0",
    cash_received: "4000.00",
    card_received: "5000.00",
    cash_in_total: "9000.00",
    supplier_paid_total: "3000.00",
    net_cashflow: "6000.00",
    receivables_current: "2000.00",
    payables_current: "9000.00",
    avg_sale_value: "5500.00",
    stock_value_cost: "23500.00",
    stock_value_retail: "59000.00",
    low_stock_count: 1,
  },
  daily: [
    { date: "2026-12-19", sales_count: 1, revenue: "6000.00" },
    { date: "2026-12-22", sales_count: 1, revenue: "5000.00" },
  ],
};

const debtsPayload = {
  receivables_total: "2000.00",
  payables_total: "9000.00",
  receivables: [
    {
      customer_id: "c1",
      name: "Aziz Karimov",
      phone: "+998901234567",
      sales_count: 1,
      outstanding: "2000.00",
      is_archived: false,
    },
  ],
  payables: [
    {
      supplier_id: "s1",
      name: "Oloy",
      phone: "+998901112233",
      purchases_count: 2,
      total_purchases: "19000.00",
      paid_amount: "10000.00",
      outstanding: "9000.00",
    },
  ],
};

const unpaidPurchase = {
  id: "purchase-debt-1",
  number: "P-2026-000010",
  supplier: "s1",
  supplier_name: "Oloy",
  total_amount: "19000.00",
  paid_amount: "10000.00",
  outstanding: "9000.00",
  note: "",
  cost_updated: false,
  items: [
    {
      id: "pi1",
      product: { id: "p1", name: "Shakar", pack_size: 6 },
      product_name: "Shakar",
      pack_size: 6,
      quantity: "2.000",
      unit_cost: "9500.00",
      line_total: "19000.00",
    },
  ],
  payments: [
    {
      id: "pay1",
      amount: "10000.00",
      method: "cash",
      paid_at: "2026-12-18T10:00:00Z",
      created_at: "2026-12-18T10:00:00Z",
    },
  ],
  created_at: "2026-12-18T10:00:00Z",
};

const paidPurchase = {
  ...unpaidPurchase,
  id: "purchase-debt-paid",
  number: "P-2026-000009",
  paid_amount: "19000.00",
  outstanding: "0.00",
};

const unpaidSale = {
  id: "sale-debt-1",
  number: "S-2026-000020",
  customer_id: "c1",
  customer_name: "Aziz Karimov",
  sale_type: "wholesale",
  status: "completed",
  total_amount: "6000.00",
  paid_amount: "4000.00",
  refunded_amount: "0.00",
  outstanding: "2000.00",
  created_at: "2026-12-18T10:00:00Z",
};

const paidSale = {
  ...unpaidSale,
  id: "sale-paid",
  number: "S-2026-000019",
  total_amount: "5000.00",
  paid_amount: "5000.00",
  outstanding: "0.00",
};

const firstProduct = {
  product_id: "p1",
  product_name: "Shakar",
  quantity_sold: "1.000",
  sales_count: 1,
  revenue: "9000.00",
  cogs: "6000.00",
  gross_profit: "3000.00",
};

const secondProduct = {
  product_id: "p2",
  product_name: "Tuz",
  quantity_sold: "6.000",
  sales_count: 2,
  revenue: "2000.00",
  cogs: "500.00",
  gross_profit: "1500.00",
};

const fourteenDays = Array.from({ length: 14 }, (_, index) => ({
  date: `2026-12-${String(index + 8).padStart(2, "0")}`,
  sales_count: 1,
  revenue: "1000.00",
}));

let calls: string[] = [];
let summaryPayload = summary;
let productsPayload = [firstProduct, secondProduct];
let debtsResponse = debtsPayload;
let purchasesPayload = [unpaidPurchase, paidPurchase];
let purchasePaymentCalls: Array<{ url: string; init: RequestInit }> = [];
let customerSalesPayload = [unpaidSale, paidSale];
let salePaymentCalls: Array<{ url: string; init: RequestInit }> = [];
let objectUrlSpy: ReturnType<typeof vi.fn>;
let revokeUrlSpy: ReturnType<typeof vi.fn>;
let clickSpy: ReturnType<typeof vi.spyOn>;

function buildFetchMock() {
  return vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push(url);
    const parsed = new URL(url, "http://localhost");
    const method = init?.method ?? "GET";
    if (
      parsed.pathname.startsWith("/api/v1/sales/") &&
      parsed.pathname.endsWith("/payments") &&
      method === "POST"
    ) {
      salePaymentCalls.push({ url, init: init as RequestInit });
      return jsonResponse(
        {
          data: {
            ...unpaidSale,
            paid_amount: "5500.00",
            outstanding: "500.00",
            dedupe: false,
          },
        },
        201,
      );
    }
    if (
      parsed.pathname.startsWith("/api/v1/customers/") &&
      parsed.pathname.endsWith("/sales") &&
      method === "GET"
    ) {
      return jsonResponse({
        data: customerSalesPayload,
        page: { next_cursor: null, has_more: false },
      });
    }
    if (
      parsed.pathname.startsWith("/api/v1/purchases/") &&
      parsed.pathname.endsWith("/payments") &&
      method === "POST"
    ) {
      purchasePaymentCalls.push({ url, init: init as RequestInit });
      const body = JSON.parse(String(init?.body));
      return jsonResponse(
        {
          data: {
            ...unpaidPurchase,
            paid_amount: "14000.00",
            outstanding: "5000.00",
            payments: [
              ...unpaidPurchase.payments,
              {
                id: "pay2",
                amount: body.amount,
                method: body.method,
                paid_at: "2026-12-18T11:00:00Z",
                created_at: "2026-12-18T11:00:00Z",
              },
            ],
          },
        },
        201,
      );
    }
    if (parsed.pathname === "/api/v1/purchases" && method === "GET") {
      return jsonResponse({ data: purchasesPayload });
    }
    if (parsed.pathname === "/api/v1/analytics/summary") {
      return jsonResponse({ data: summaryPayload });
    }
    if (parsed.pathname === "/api/v1/analytics/debts") {
      return jsonResponse({ data: debtsResponse });
    }
    if (parsed.pathname === "/api/v1/analytics/top-products") {
      const sorted = [...productsPayload].sort((left, right) =>
        parsed.searchParams.get("sort") === "revenue"
          ? Number(right.revenue) - Number(left.revenue)
          : Number(right.quantity_sold) - Number(left.quantity_sold),
      );
      return jsonResponse({ data: sorted });
    }
    if (parsed.pathname === "/api/v1/analytics/export.xlsx") {
      return {
        ok: true,
        status: 200,
        headers: new Headers({
          "Content-Disposition": 'attachment; filename="savdoos-hisobot-2026-12-19.xlsx"',
        }),
        blob: async () =>
          new Blob(["excel"], {
            type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          }),
      } as unknown as Response;
    }
    throw new Error(`unexpected request: ${url}`);
  });
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <AccountingPage />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("AccountingPage", () => {
  beforeEach(() => {
    calls = [];
    summaryPayload = summary;
    productsPayload = [firstProduct, secondProduct];
    debtsResponse = debtsPayload;
    purchasesPayload = [unpaidPurchase, paidPurchase];
    purchasePaymentCalls = [];
    customerSalesPayload = [unpaidSale, paidSale];
    salePaymentCalls = [];
    setAccessToken("tok");
    objectUrlSpy = vi.fn(() => "blob:report");
    revokeUrlSpy = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      value: objectUrlSpy,
      configurable: true,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      value: revokeUrlSpy,
      configurable: true,
    });
    clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    vi.stubGlobal("fetch", buildFetchMock());
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    setAccessToken(null);
  });

  it("renders the one-look P&L summary without duplicate cards or the sales log", async () => {
    const today = localToday();
    renderPage();

    expect(
      await screen.findByRole("heading", { name: "Buxgalteriya hisoboti" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("MOLIYAVIY NAZORAT • Savdo va foyda tahlili"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bugun" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("button", { name: "Barcha vaqt" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );

    const hero = await screen.findByRole("region", { name: "Sof savdo tushumi" });
    expect(within(hero).getByText("Sof savdo tushumi")).toBeInTheDocument();
    expect(within(hero).getByText("2 ta sotuv")).toBeInTheDocument();
    expect(within(hero).getAllByText(/11\D?000 so'm/).length).toBeGreaterThan(0);
    expect(within(hero).getByText("Yalpi foyda")).toBeInTheDocument();
    expect(within(hero).getByText("Tannarx")).toBeInTheDocument();
    expect(within(hero).getByText("Tannarx qoplami")).toBeInTheDocument();
    expect(within(hero).getByText(/4\D?500 so'm/)).toBeInTheDocument();
    expect(within(hero).getByText(/6\D?500 so'm/)).toBeInTheDocument();
    expect(within(hero).getByRole("progressbar", { name: "Tannarx qoplami" })).toHaveAttribute(
      "aria-valuenow",
      "100",
    );

    const cashflow = screen.getByRole("region", { name: "Pul oqimi" });
    expect(within(cashflow).getByText("Kirim")).toBeInTheDocument();
    expect(
      within(cashflow).getByText("Qarz to'lovlari ham shu yerga qo'shiladi"),
    ).toBeInTheDocument();
    expect(within(cashflow).getByText(/9\D?000 so'm/)).toBeInTheDocument();
    expect(within(cashflow).getByText("Chiqim")).toBeInTheDocument();
    expect(
      within(cashflow).getByText("Yetkazib beruvchilarga to'lovlar"),
    ).toBeInTheDocument();
    expect(within(cashflow).getByText(/3\D?000 so'm/)).toBeInTheDocument();
    expect(within(cashflow).getByText("Sof pul oqimi")).toBeInTheDocument();
    expect(within(cashflow).getByText(/6\D?000 so'm/)).toBeInTheDocument();

    const payments = screen.getByRole("region", { name: "TUSHUM TARKIBI & TO'LOVLAR" });
    expect(within(payments).getByText("Naqd")).toBeInTheDocument();
    expect(within(payments).getByText("Karta")).toBeInTheDocument();
    expect(within(payments).getByText("Qarz")).toBeInTheDocument();
    expect(within(payments).getByText(/4\D?000 so'm/)).toBeInTheDocument();
    expect(within(payments).getByText(/5\D?000 so'm/)).toBeInTheDocument();
    expect(within(payments).getByText(/2\D?000 so'm/)).toBeInTheDocument();
    expect(within(payments).getByText("36%")).toBeInTheDocument();
    expect(within(payments).getByText("45%")).toBeInTheDocument();
    expect(within(payments).getByText("18%")).toBeInTheDocument();
    expect(
      within(payments).getByRole("img", {
        name: "Naqd 36%, Karta 45%, Qarz 18%",
      }),
    ).toBeInTheDocument();
    expect(within(payments).getByText("O'rtacha sotuv")).toBeInTheDocument();
    expect(within(payments).getByText(/5\D?500 so'm/)).toBeInTheDocument();
    expect(within(payments).getByText("Mijozlar")).toBeInTheDocument();
    expect(within(payments).getByText("1 ta mijoz")).toBeInTheDocument();
    expect(within(payments).getByText("Qaytarishlar")).toBeInTheDocument();
    expect(within(payments).getByText("Yo'q")).toBeInTheDocument();
    expect(within(payments).queryByText("0 so'm")).not.toBeInTheDocument();

    expect(screen.getByText("2 ta savdo kuni")).toBeInTheDocument();
    expect(screen.queryByText("So'nggi 14 kun")).not.toBeInTheDocument();
    expect(
      await screen.findByText(/Ombor: 23\D?500 so'm \| 1 ta kam qolgan/),
    ).toBeInTheDocument();

    expect(screen.getByText("Shakar")).toBeInTheDocument();
    expect(screen.getByText("Tuz")).toBeInTheDocument();
    expect(screen.getByText(/Foyda: 3\D?000 so'm/)).toBeInTheDocument();
    const salesLink = screen.getByRole("link", { name: /Sotuvlarni ko'rish/ });
    expect(salesLink).toHaveAttribute("href", "/sales");
    expect(screen.getByRole("button", { name: "Qarz olish" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    expect(screen.getByRole("button", { name: "Qarz to'lash" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    expect(screen.getAllByRole("link")).toHaveLength(1);

    expect(screen.queryByText("Sotuvlar soni")).not.toBeInTheDocument();
    expect(screen.queryByText("Batafsil ko'rsatkichlar")).not.toBeInTheDocument();
    expect(screen.queryByText("Siz kiritgan tannarx asosida")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Batafsil" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Barcha sotuvlar" })).not.toBeInTheDocument();
    expect(screen.queryByText("Barcha sotuvlar")).not.toBeInTheDocument();
    expect(screen.queryByText("S-2026-000001")).not.toBeInTheDocument();

    const summaryRequest = calls.find((url) => url.includes("/analytics/summary"));
    const topRequest = calls.find((url) => url.includes("/analytics/top-products"));
    expect(summaryRequest).toBeDefined();
    expect(topRequest).toBeDefined();
    const summaryUrl = new URL(summaryRequest ?? "", "http://localhost");
    const topUrl = new URL(topRequest ?? "", "http://localhost");
    expect(summaryUrl.pathname).toBe("/api/v1/analytics/summary");
    expect(summaryUrl.searchParams.get("from")).toBe(today);
    expect(summaryUrl.searchParams.get("to")).toBe(today);
    expect(topUrl.searchParams.get("from")).toBe(today);
    expect(topUrl.searchParams.get("to")).toBe(today);
    expect(topUrl.searchParams.get("sort")).toBe("quantity");
    expect(topUrl.searchParams.get("limit")).toBe("10");
    expect(calls.some((url) => url.includes("/analytics/sales"))).toBe(false);
  });

  it("matches the daily period label to the returned buckets and supports hover, tap and keyboard tooltips", async () => {
    summaryPayload = { ...summary, daily: fourteenDays };
    const user = userEvent.setup();
    renderPage();

    expect(await screen.findByText("So'nggi 14 kun")).toBeInTheDocument();
    expect(screen.queryByText("2 ta savdo kuni")).not.toBeInTheDocument();

    const chart = screen.getByRole("region", { name: "Kunlik savdo" });
    expect(within(chart).getAllByRole("button")).toHaveLength(14);
    const dayButton = within(chart).getByRole("button", {
      name: /19\.12\.2026: 1\D?000 so'm, 1 ta sotuv/,
    });

    await user.hover(dayButton);
    const hoverTip = await screen.findByRole("tooltip");
    expect(hoverTip).toHaveTextContent("19.12.2026");
    expect(hoverTip).toHaveTextContent(/1\D?000 so'm/);
    expect(hoverTip).toHaveTextContent("1 ta sotuv");
    expect(dayButton).toHaveAttribute("aria-describedby", hoverTip.id);

    await user.unhover(dayButton);
    await waitFor(() =>
      expect(screen.queryByRole("tooltip")).not.toBeInTheDocument(),
    );

    await user.click(dayButton);
    expect(await screen.findByRole("tooltip")).toBeInTheDocument();
    expect(dayButton).toHaveAttribute("aria-pressed", "true");
    await user.click(dayButton);
    await waitFor(() =>
      expect(screen.queryByRole("tooltip")).not.toBeInTheDocument(),
    );

    dayButton.focus();
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("tooltip")).toBeInTheDocument();
  });

  it("shows debt totals by default and loads who owes what only when details are opened", async () => {
    const user = userEvent.setup();
    renderPage();

    const debtsRegion = await screen.findByRole("region", { name: "Qarzdorlik" });
    expect(within(debtsRegion).getByText("Bizga qarzdorlar")).toBeInTheDocument();
    expect(within(debtsRegion).getByText("Biz qarzdormiz")).toBeInTheDocument();
    expect(within(debtsRegion).getByText(/2\D?000 so'm/)).toBeInTheDocument();
    expect(within(debtsRegion).getByText(/9\D?000 so'm/)).toBeInTheDocument();
    expect(within(debtsRegion).queryByText("Aziz Karimov")).not.toBeInTheDocument();
    expect(within(debtsRegion).queryByText("Oloy")).not.toBeInTheDocument();
    expect(calls.some((url) => url.includes("/analytics/debts"))).toBe(false);

    const detailsButton = within(debtsRegion).getByRole("button", { name: "Batafsil" });
    expect(detailsButton).toHaveAttribute("aria-expanded", "false");
    await user.click(detailsButton);

    expect(detailsButton).toHaveAttribute("aria-expanded", "true");
    expect(await within(debtsRegion).findByText("Aziz Karimov")).toBeInTheDocument();
    expect(within(debtsRegion).getByText("Oloy")).toBeInTheDocument();
    expect(within(debtsRegion).getByText(/\+998901112233/)).toBeInTheDocument();
    expect(within(debtsRegion).getByText(/1 ta sotuv/)).toBeInTheDocument();
    expect(within(debtsRegion).getByText(/2 ta xarid/)).toBeInTheDocument();
    expect(within(debtsRegion).getAllByText(/9\D?000 so'm/).length).toBeGreaterThan(0);
    expect(calls.some((url) => url.includes("/analytics/debts"))).toBe(true);

    const customerLink = within(debtsRegion).getByRole("link", { name: "Aziz Karimov" });
    expect(customerLink).toHaveAttribute("href", "/customers/c1");
    expect(
      within(debtsRegion).getByRole("link", { name: /Xaridlar bo'limi/ }),
    ).toHaveAttribute("href", "/purchases");

    await user.click(within(debtsRegion).getByRole("button", { name: "Yashirish" }));
    expect(within(debtsRegion).queryByText("Aziz Karimov")).not.toBeInTheDocument();
  });

  it("pays a supplier debt from Accounting", async () => {
    const user = userEvent.setup();
    renderPage();

    const debtsRegion = await screen.findByRole("region", { name: "Qarzdorlik" });
    expect(within(debtsRegion).getByRole("button", { name: "Qarz olish" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    const payDebtButton = within(debtsRegion).getByRole("button", { name: "Qarz to'lash" });
    expect(payDebtButton).toHaveAttribute("aria-expanded", "false");
    expect(calls.some((url) => url.includes("/api/v1/purchases"))).toBe(false);

    await user.click(payDebtButton);
    expect(payDebtButton).toHaveAttribute("aria-expanded", "true");
    expect(await within(debtsRegion).findByText(/P-2026-000010/)).toBeInTheDocument();
    expect(within(debtsRegion).queryByText(/P-2026-000009/)).not.toBeInTheDocument();
    expect(within(debtsRegion).getByText("Qarzdorlik")).toBeInTheDocument();

    await user.click(within(debtsRegion).getByRole("button", { name: "To'lov kiritish" }));
    const amountInput = within(debtsRegion).getByLabelText("To'lov summasi");
    expect(amountInput).toHaveValue("9.000,00");
    await user.clear(amountInput);
    await user.type(amountInput, "4000");
    await user.selectOptions(within(debtsRegion).getByLabelText("To'lov usuli"), "transfer");
    await user.click(within(debtsRegion).getByRole("button", { name: "To'lovni saqlash" }));

    await waitFor(() => expect(purchasePaymentCalls).toHaveLength(1));
    const call = purchasePaymentCalls[0]!;
    expect(call.url).toBe("/api/v1/purchases/purchase-debt-1/payments");
    expect(call.init.method).toBe("POST");
    const body = JSON.parse(String(call.init.body));
    expect(body.amount).toBe("4000");
    expect(body.method).toBe("transfer");
    const headers = call.init.headers as Record<string, string>;
    expect(headers["Idempotency-Key"]).toBe(body.operation_id);
  });

  it("opens Bizga qarzdorlar from Qarz olish and records a customer debt payment", async () => {
    const user = userEvent.setup();
    renderPage();

    const debtsRegion = await screen.findByRole("region", { name: "Qarzdorlik" });
    const takeDebtButton = within(debtsRegion).getByRole("button", { name: "Qarz olish" });
    expect(takeDebtButton).toHaveAttribute("aria-expanded", "false");
    await user.click(takeDebtButton);

    expect(takeDebtButton).toHaveAttribute("aria-expanded", "true");
    const receivablesPanel = document.getElementById("accounting-debt-receivables");
    expect(receivablesPanel).not.toBeNull();
    const panel = receivablesPanel as HTMLElement;
    expect(await within(panel).findByText("Bizga qarzdorlar")).toBeInTheDocument();
    expect(within(panel).getByText("Aziz Karimov")).toBeInTheDocument();
    expect(within(panel).getByText(/2\D?000 so'm/)).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: "Aziz Karimov" })).toHaveAttribute(
      "href",
      "/customers/c1",
    );
    expect(calls.some((url) => url.includes("/api/v1/sales"))).toBe(false);

    await user.click(
      within(panel).getByRole("button", { name: "To'lov qabul qilish" }),
    );
    const saleSelect = await within(panel).findByLabelText("To'lanmagan sotuv");
    expect(saleSelect).toHaveValue("sale-debt-1");
    expect(within(panel).queryByText(/S-2026-000019/)).not.toBeInTheDocument();
    const amountInput = within(panel).getByLabelText("To'lov summasi");
    expect(amountInput).toHaveValue("2.000,00");
    await user.clear(amountInput);
    await user.type(amountInput, "1500");
    await user.selectOptions(within(panel).getByLabelText("To'lov usuli"), "card");
    await user.click(
      within(panel).getByRole("button", { name: "To'lovni saqlash" }),
    );

    await waitFor(() => expect(salePaymentCalls).toHaveLength(1));
    const call = salePaymentCalls[0]!;
    expect(call.url).toBe("/api/v1/sales/sale-debt-1/payments");
    expect(call.init.method).toBe("POST");
    const body = JSON.parse(String(call.init.body));
    expect(body.amount).toBe("1500.00");
    expect(body.method).toBe("card");
    const headers = call.init.headers as Record<string, string>;
    expect(headers["Idempotency-Key"]).toBe(body.operation_id);
    expect(
      await within(panel).findByText("To'lov qabul qilindi"),
    ).toBeInTheDocument();
  });

  it("changes product ranking, applies presets and custom dates without fetching sales logs", async () => {
    const user = userEvent.setup();
    const now = new Date();
    const today = localToday();
    const monthStart = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-01`;
    renderPage();

    await screen.findByText(/Ombor:/);

    await user.click(
      screen.getByRole("button", { name: "Tushum bo'yicha" }),
    );
    await waitFor(() => {
      expect(
        calls.some(
          (url) =>
            url.includes("/analytics/top-products") && url.includes("sort=revenue"),
        ),
      ).toBe(true);
    });
    expect(
      screen.getByRole("button", { name: "Tushum bo'yicha" }),
    ).toHaveAttribute("aria-pressed", "true");
    const topSection = screen
      .getByRole("heading", { name: "Eng ko'p sotilgan mahsulotlar" })
      .closest("section");
    expect(topSection).not.toBeNull();
    const topText = within(topSection as HTMLElement).getAllByText(/Shakar|Tuz/);
    expect(topText[0]).toHaveTextContent("Shakar");

    const fromInput = screen.getByLabelText("Boshlanish sanasi") as HTMLInputElement;
    const toInput = screen.getByLabelText("Tugash sanasi") as HTMLInputElement;

    await user.click(screen.getByRole("button", { name: "Barcha vaqt" }));
    expect(fromInput).toHaveValue("");
    expect(toInput).toHaveValue("");
    await waitFor(() => {
      expect(
        calls.some(
          (url) =>
            url.includes("/analytics/summary") &&
            !url.includes("from=") &&
            !url.includes("to="),
        ),
      ).toBe(true);
    });

    await user.click(screen.getByRole("button", { name: "Shu oy" }));
    expect(fromInput).toHaveValue(monthStart);
    expect(toInput).toHaveValue(today);
    await waitFor(() => {
      expect(
        calls.some(
          (url) =>
            url.includes("/analytics/summary") &&
            url.includes(`from=${monthStart}`) &&
            url.includes(`to=${today}`),
        ),
      ).toBe(true);
    });

    await user.click(screen.getByRole("button", { name: "Bugun" }));
    expect(fromInput).toHaveValue(today);
    expect(toInput).toHaveValue(today);
    await waitFor(() => {
      expect(
        calls.some(
          (url) =>
            url.includes("/analytics/summary") &&
            url.includes(`from=${today}`) &&
            url.includes(`to=${today}`),
        ),
      ).toBe(true);
    });

    const rangeButton = screen.getByRole("button", { name: "Sana oralig'i" });
    expect(rangeButton).toHaveAttribute("aria-expanded", "false");
    await user.click(rangeButton);
    expect(rangeButton).toHaveAttribute("aria-expanded", "true");
    expect(fromInput).toBeVisible();

    fireEvent.change(fromInput, { target: { value: "2026-12-01" } });
    fireEvent.change(toInput, { target: { value: "2026-12-02" } });
    await waitFor(() => {
      expect(
        calls.some(
          (url) =>
            url.includes("/analytics/summary") &&
            url.includes("from=2026-12-01") &&
            url.includes("to=2026-12-02"),
        ),
      ).toBe(true);
    });

    await user.keyboard("{Escape}");
    expect(rangeButton).toHaveAttribute("aria-expanded", "false");
    expect(rangeButton).toHaveFocus();
    expect(calls.some((url) => url.includes("/analytics/sales"))).toBe(false);
  });

  it("renders useful empty states when the period and stock are empty", async () => {
    summaryPayload = {
      ...summary,
      metrics: {
        ...summary.metrics,
        sales_count: 0,
        customers_count: 0,
        revenue_gross: "0.00",
        refunds: "0.00",
        revenue_net: "0.00",
        cogs: "0.00",
        gross_profit: "0.00",
        cost_coverage_pct: "100.0",
        cash_received: "0.00",
        card_received: "0.00",
        cash_in_total: "0.00",
        supplier_paid_total: "0.00",
        net_cashflow: "0.00",
        receivables_current: "0.00",
        payables_current: "0.00",
        avg_sale_value: "0.00",
        stock_value_cost: "0.00",
        stock_value_retail: "0.00",
        low_stock_count: 0,
      },
      daily: [],
    };
    productsPayload = [];
    debtsResponse = {
      receivables_total: "0.00",
      payables_total: "0.00",
      receivables: [],
      payables: [],
    };
    purchasesPayload = [];
    renderPage();

    expect(await screen.findByText("Bu davrda sotuv yo'q")).toBeInTheDocument();
    expect(
      await screen.findByText("Bu davrda sotilgan mahsulot yo'q"),
    ).toBeInTheDocument();
    expect(screen.getByText("Ombor: 0 so'm")).toBeInTheDocument();
    const payments = screen.getByRole("region", { name: "TUSHUM TARKIBI & TO'LOVLAR" });
    expect(within(payments).getAllByText("0%")).toHaveLength(3);
    expect(within(payments).getByRole("img", { name: "Naqd 0%, Karta 0%, Qarz 0%" })).toBeInTheDocument();
    const cashflow = screen.getByRole("region", { name: "Pul oqimi" });
    expect(within(cashflow).getAllByText("0 so'm")).toHaveLength(3);
    const debtsRegion = screen.getByRole("region", { name: "Qarzdorlik" });
    await userEvent.click(
      within(debtsRegion).getByRole("button", { name: "Qarz to'lash" }),
    );
    expect(
      await within(debtsRegion).findByText("To'lanishi kerak bo'lgan xarid yo'q"),
    ).toBeInTheDocument();
    await userEvent.click(
      within(debtsRegion).getByRole("button", { name: "Qarz olish" }),
    );
    const emptyReceivables = document.getElementById("accounting-debt-receivables");
    expect(emptyReceivables).not.toBeNull();
    expect(
      await within(emptyReceivables as HTMLElement).findByText("Mijozlar bizga qarzdor emas"),
    ).toBeInTheDocument();
  });

  it("downloads the Excel workbook for the selected period", async () => {
    const user = userEvent.setup();
    const today = localToday();
    renderPage();
    await screen.findByText(/Ombor:/);

    await user.click(screen.getByRole("button", { name: "Excel yuklab olish" }));

    await waitFor(() => {
      expect(
        calls.some((url) => url.includes("/api/v1/analytics/export.xlsx")),
      ).toBe(true);
      expect(objectUrlSpy).toHaveBeenCalledTimes(1);
      expect(clickSpy).toHaveBeenCalledTimes(1);
    });
    const exportCall = calls.find((url) => url.includes("/api/v1/analytics/export.xlsx"));
    const exportUrl = new URL(exportCall ?? "", "http://localhost");
    expect(exportUrl.pathname).toBe("/api/v1/analytics/export.xlsx");
    expect(exportUrl.searchParams.get("from")).toBe(today);
    expect(exportUrl.searchParams.get("to")).toBe(today);
    await waitFor(
      () => expect(revokeUrlSpy).toHaveBeenCalledWith("blob:report"),
      { timeout: 2000 },
    );
    expect(screen.getByRole("button", { name: "Excel yuklab olish" })).toBeEnabled();
  });
});
