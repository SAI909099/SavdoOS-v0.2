import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { setAccessToken } from "../lib/session";
import { CustomerDetailPage } from "./CustomerDetailPage";
import { CustomersPage } from "./CustomersPage";

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

const customer = {
  id: "c1",
  name: "Ali Valiyev",
  phone: "+998901234567",
  note: "Doimiy mijoz",
  is_archived: false,
  created_at: "2026-12-16T10:00:00Z",
  updated_at: "2026-12-16T10:00:00Z",
};

const saleSummary = {
  id: "s1",
  number: "S-00001",
  customer_id: "c1",
  customer_name: "Ali Valiyev",
  sale_type: "retail",
  status: "completed",
  total_amount: "12000.00",
  paid_amount: "5000.00",
  refunded_amount: "0.00",
  outstanding: "7000.00",
  created_at: "2026-12-17T10:00:00Z",
};

const payment = {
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

const botLink = {
  configured: true,
  username: "savdoos_bot",
  url: "https://t.me/savdoos_bot?start=test",
  linked_customers: 2,
};

const botEvent = {
  id: "e1",
  kind: "start",
  status: "linked",
  customer_id: null,
  customer_name: null,
  telegram_id: 12345,
  telegram_username: "ali_bot",
  telegram_name: "Telegram mijoz",
  sale_id: null,
  sale_number: "",
  message_preview: "",
  error: "",
  created_at: "2026-12-19T10:00:00Z",
};

function renderAt(entry: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <MemoryRouter initialEntries={[entry]}>
      <QueryClientProvider client={client}>
        <Routes>
          <Route path="/customers" element={<CustomersPage />} />
          <Route path="/customers/:customerId" element={<CustomerDetailPage />} />
        </Routes>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("CustomersPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessToken(null);
  });

  it("lists customers and creates a new one", async () => {
    setAccessToken("tok");
    const customers: Array<typeof customer> = [customer];
    const postCalls: Array<{ body: unknown }> = [];
    const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/api/v1/customers") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { name: string; phone: string };
        postCalls.push({ body });
        const created = {
          ...customer,
          id: "c2",
          name: body.name,
          phone: body.phone,
          note: "",
        };
        customers.push(created);
        return jsonResponse({ data: created }, 201);
      }
      if (url.startsWith("/api/v1/customers")) {
        return jsonResponse({
          data: [...customers],
          page: { next_cursor: null, has_more: false },
        });
      }
      throw new Error(`unexpected request: ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderAt("/customers");

    expect(await screen.findByText("Ali Valiyev")).toBeInTheDocument();
    expect(screen.getByText("+998901234567")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Yangi mijoz" }));
    await user.type(screen.getByLabelText("Mijoz ismi"), "Zilola");
    await user.type(screen.getByLabelText("Telefon raqami"), "+998911112233");
    await user.click(screen.getByRole("button", { name: "Mijozni saqlash" }));

    expect(await screen.findByText("Zilola")).toBeInTheDocument();
    expect(postCalls).toEqual([
      { body: { name: "Zilola", phone: "+998911112233" } },
    ]);
  });

  it("shows balance, sales and payments history and archives the customer", async () => {
    setAccessToken("tok");
    let current = { ...customer };
    const patchCalls: Array<{ body: unknown }> = [];
    const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/customers/c1") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body)) as { is_archived?: boolean };
        patchCalls.push({ body });
        current = { ...current, is_archived: Boolean(body.is_archived) };
        return jsonResponse({ data: current });
      }
      if (url.endsWith("/api/v1/customers/c1/balance")) {
        return jsonResponse({
          data: {
            customer_id: "c1",
            sales_count: 1,
            total_sales: "12000.00",
            paid_amount: "5000.00",
            refunded_amount: "0.00",
            outstanding: "7000.00",
          },
        });
      }
      if (url.startsWith("/api/v1/customers/c1/sales")) {
        return jsonResponse({
          data: [saleSummary],
          page: { next_cursor: null, has_more: false },
        });
      }
      if (url.startsWith("/api/v1/customers/c1/payments")) {
        return jsonResponse({
          data: [payment],
          page: { next_cursor: null, has_more: false },
        });
      }
      if (url.endsWith("/api/v1/customers/c1")) {
        return jsonResponse({ data: current });
      }
      throw new Error(`unexpected request: ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderAt("/customers/c1");

    expect(await screen.findByText("Ali Valiyev")).toBeInTheDocument();
    expect(screen.getByText("Doimiy mijoz")).toBeInTheDocument();
    expect(await screen.findByText("7 000 so'm")).toBeInTheDocument();
    expect(screen.getByText("12 000 so'm")).toBeInTheDocument();
    expect(screen.getAllByText("5 000 so'm").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("1")).toBeInTheDocument();
    expect(screen.getAllByText("S-00001").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "To'lovni qo'shish" })).toHaveAttribute(
      "href",
      "/sales/s1",
    );

    await user.click(screen.getByRole("button", { name: "Arxivlash" }));
    await waitFor(() => expect(patchCalls).toEqual([{ body: { is_archived: true } }]));
    expect(
      await screen.findByRole("button", { name: "Arxivdan qaytarish" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Arxivda")).toBeInTheDocument();
  });

  it("keeps bot events hidden by default and loads them only when opened", async () => {
    setAccessToken("tok");
    const calls: string[] = [];
    const fetchMock = vi.fn(async (input: string | URL) => {
      const url = String(input);
      calls.push(url);
      if (url.startsWith("/api/v1/customers")) {
        return jsonResponse({
          data: [],
          page: { next_cursor: null, has_more: false },
        });
      }
      if (url === "/api/v1/customer-bot/link") {
        return jsonResponse({ data: botLink });
      }
      if (url.startsWith("/api/v1/customer-bot/events")) {
        return jsonResponse({ data: [botEvent] });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderAt("/customers");

    const toggle = await screen.findByRole("button", { name: "Bot hodisalari" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(await screen.findByText("Mijozlar topilmadi")).toBeInTheDocument();
    expect(screen.queryByText("Telegram mijoz (@ali_bot)")).not.toBeInTheDocument();
    expect(screen.queryByText("Hozircha bot hodisalari yo'q")).not.toBeInTheDocument();
    expect(calls.some((url) => url.includes("/customer-bot/events"))).toBe(false);

    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(await screen.findByText("Telegram mijoz (@ali_bot)")).toBeInTheDocument();
    expect(screen.getByText("Start")).toBeInTheDocument();
    expect(screen.getByText("Ulandi")).toBeInTheDocument();
    const eventCalls = calls.filter((url) => url.includes("/customer-bot/events"));
    expect(eventCalls).toHaveLength(1);
    expect(eventCalls[0]).toContain("limit=10");

    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Telegram mijoz (@ali_bot)")).not.toBeInTheDocument();
  });

  it("shows an error with retry when opened bot events fail to load", async () => {
    setAccessToken("tok");
    let failEvents = true;
    const fetchMock = vi.fn(async (input: string | URL) => {
      const url = String(input);
      if (url.startsWith("/api/v1/customers")) {
        return jsonResponse({
          data: [],
          page: { next_cursor: null, has_more: false },
        });
      }
      if (url === "/api/v1/customer-bot/link") {
        return jsonResponse({ data: botLink });
      }
      if (url.startsWith("/api/v1/customer-bot/events")) {
        if (failEvents) {
          return jsonResponse(
            {
              error: {
                code: "server_error",
                message: "Hodisalarni yuklab bo'lmadi",
                details: null,
                request_id: "test",
              },
            },
            500,
          );
        }
        return jsonResponse({ data: [botEvent] });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderAt("/customers");

    const toggle = await screen.findByRole("button", { name: "Bot hodisalari" });
    expect(screen.queryByText("Hodisalarni yuklab bo'lmadi")).not.toBeInTheDocument();
    await user.click(toggle);
    expect(await screen.findByText("Hodisalarni yuklab bo'lmadi")).toBeInTheDocument();

    failEvents = false;
    await user.click(screen.getByRole("button", { name: "Qayta urinish" }));
    expect(await screen.findByText("Telegram mijoz (@ali_bot)")).toBeInTheDocument();
    expect(screen.queryByText("Hodisalarni yuklab bo'lmadi")).not.toBeInTheDocument();
  });
});
