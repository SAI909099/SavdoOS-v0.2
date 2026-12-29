import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { setAccessToken } from "../lib/session";
import { PosPage } from "./PosPage";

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
  category: { id: "cat-food", name: "Oziq-ovqat" },
  cost_price: "9000.00",
  retail_price: "12000.00",
  wholesale_price: "11000.00",
  min_stock: "5.000",
  pack_size: 10,
  stock_quantity: "15.000",
  image: null,
  is_archived: false,
  price_tiers: [],
  created_at: "2026-12-16T10:00:00Z",
  updated_at: "2026-12-16T10:00:00Z",
};

const customer = {
  id: "c1",
  name: "Ali Valiyev",
  phone: "+998901234567",
  note: "",
  is_archived: false,
  created_at: "2026-12-16T10:00:00Z",
  updated_at: "2026-12-16T10:00:00Z",
};

const saleDetail = {
  id: "s1",
  number: "S-00001",
  customer_id: null,
  customer_name: null,
  customer_phone: null,
  created_by_name: "Kassir",
  sale_type: "retail",
  status: "completed",
  subtotal: "24000.00",
  line_discount_amount: "0.00",
  sale_discount_type: "none",
  sale_discount_value: "0.00",
  sale_discount_amount: "0.00",
  total_amount: "24000.00",
  paid_amount: "24000.00",
  refunded_amount: "0.00",
  outstanding: "0.00",
  note: "",
  items: [
    {
      id: "i1",
      product_id: "p1",
      product_name: "Shakar 1kg",
      unit_name: "pachka",
      pack_size: 10,
      quantity: "2.000",
      unit_price: "12000.00",
      unit_cost: "9000.00",
      pricing_mode: "retail",
      gross_amount: "24000.00",
      discount_type: "none",
      discount_value: "0.00",
      discount_amount: "0.00",
      line_total: "24000.00",
      returned_quantity: "0.000",
      created_at: "2026-12-17T10:00:00Z",
    },
  ],
  payments: [
    {
      id: "pay1",
      sale_id: "s1",
      sale_number: "S-00001",
      customer_name: null,
      operation_id: "00000000-0000-4000-8000-000000000001",
      amount: "24000.00",
      method: "cash",
      paid_at: "2026-12-17T10:00:00Z",
      reversal_of_id: null,
      is_reversal: false,
      reason: "",
      sale_outstanding: "0.00",
      created_at: "2026-12-17T10:00:00Z",
    },
  ],
  returns: [],
  created_at: "2026-12-17T10:00:00Z",
  dedupe: false,
};

const receipt = {
  shop: { name: "SavdoOS Demo" },
  number: "S-00001",
  status: "completed",
  sale_type: "retail",
  created_at: "2026-12-17T10:00:00Z",
  customer: null,
  cashier: "Kassir",
  items: [
    {
      product_name: "Shakar 1kg",
      unit_name: "pachka",
      pack_size: 10,
      quantity: "2.000",
      unit_price: "12000.00",
      pricing_mode: "retail",
      discount_amount: "0.00",
      line_total: "24000.00",
    },
  ],
  subtotal: "24000.00",
  line_discount_amount: "0.00",
  sale_discount_type: "none",
  sale_discount_value: "0.00",
  sale_discount_amount: "0.00",
  total_amount: "24000.00",
  paid_amount: "24000.00",
  refunded_amount: "0.00",
  outstanding: "0.00",
  payments: [
    {
      id: "pay1",
      method: "cash",
      amount: "24000.00",
      paid_at: "2026-12-17T10:00:00Z",
      is_reversal: false,
      reversal_of_id: null,
    },
  ],
  note: "",
  footer: "Xaridingiz uchun rahmat!",
};

interface MockOptions {
  customers?: unknown[];
  onSalePost?: (attempt: number) => Promise<Response> | Response;
  categories?: Array<{ id: string; name: string }>;
  productsByCategory?: Record<string, unknown[]>;
  variantsByProduct?: Record<string, unknown[]>;
  templatesByVariant?: Record<string, unknown[]>;
  stockRows?: unknown[];
  stockByProduct?: Record<string, string>;
}

const defaultCategories = [
  { id: "cat-food", name: "Oziq-ovqat" },
  { id: "cat-drinks", name: "Ichimliklar" },
];

function buildFetchMock(options: MockOptions = {}) {
  let saleAttempts = 0;
  return vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    if (url.startsWith("/api/v1/categories")) {
      return jsonResponse({ data: options.categories ?? defaultCategories });
    }
    if (url.startsWith("/api/v1/products/") && url.includes("/variants")) {
      const productId = new URL(url, "http://localhost").pathname.split("/")[4] ?? "";
      return jsonResponse({ data: options.variantsByProduct?.[productId] ?? [] });
    }
    if (url.startsWith("/api/v1/variants/") && url.includes("/pack-templates")) {
      const variantId = new URL(url, "http://localhost").pathname.split("/")[4] ?? "";
      return jsonResponse({ data: options.templatesByVariant?.[variantId] ?? [] });
    }
    if (url.startsWith("/api/v1/products")) {
      const categoryId = new URL(url, "http://localhost").searchParams.get("category_id") ?? "";
      const defaultItems = categoryId === "cat-food" ? [product] : [];
      return jsonResponse({
        data: options.productsByCategory?.[categoryId] ?? defaultItems,
        page: { next_cursor: null, has_more: false },
      });
    }
    if (url.startsWith("/api/v1/stock")) {
      return jsonResponse({
        data: options.stockRows
          ?? (options.stockByProduct
          ? Object.entries(options.stockByProduct).map(([productId, quantity], index) => ({
              id: `b${index + 1}`,
              product: { id: productId, name: product.name, pack_size: product.pack_size },
              location_name: "Asosiy ombor",
              quantity,
            }))
          : [
              {
                id: "b1",
                product: { id: "p1", name: "Shakar 1kg", pack_size: 10 },
                location_name: "Asosiy ombor",
                quantity: "12.000",
              },
            ]),
      });
    }
    if (url.startsWith("/api/v1/customers")) {
      return jsonResponse({
        data: options.customers ?? [],
        page: { next_cursor: null, has_more: false },
      });
    }
    if (url.endsWith("/api/v1/sales") && method === "POST") {
      saleAttempts += 1;
      if (options.onSalePost) return options.onSalePost(saleAttempts);
      return jsonResponse({ data: saleDetail }, 201);
    }
    if (url.endsWith("/api/v1/sales/s1/receipt")) {
      return jsonResponse({ data: receipt });
    }
    throw new Error(`unexpected request: ${method} ${url}`);
  });
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <PosPage />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

function postCalls(fetchMock: ReturnType<typeof vi.fn>) {
  return fetchMock.mock.calls.filter(
    ([url, init]) =>
      String(url).endsWith("/api/v1/sales") &&
      (init as RequestInit | undefined)?.method === "POST",
  ) as Array<[string, RequestInit]>;
}

async function advanceToPayment(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: "Keyingi" }));
}

async function advanceToCustomer(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: "Keyingi" }));
}

async function addFoodProduct(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "Oziq-ovqat" }));
  await user.click(await screen.findByRole("button", { name: "Shakar 1kg" }));
}

describe("PosPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessToken(null);
  });

  it("starts with category selection, then shows that category's products", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock();
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();

    const foodButton = await screen.findByRole("button", { name: "Oziq-ovqat" });
    expect(screen.getByText("Kategoriyani tanlang")).toBeInTheDocument();
    expect(
      screen.getByText("Mahsulotlarni ko'rish uchun avval kategoriyani tanlang."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Shakar 1kg" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Keyingi" })).toBeDisabled();

    await user.click(foodButton);
    expect(await screen.findByText("Tanlangan kategoriya: Oziq-ovqat")).toBeInTheDocument();
    expect(foodButton).toHaveAttribute("aria-pressed", "true");
    expect(
      fetchMock.mock.calls.some(([url]) => String(url).includes("category_id=cat-food")),
    ).toBe(true);

    expect(await screen.findByText("Shakar 1kg")).toBeInTheDocument();
    expect(screen.getByText("12 000 so'm")).toBeInTheDocument();
    expect(screen.getByText(/15 pachka/)).toBeInTheDocument();
    expect(screen.getByText("Mahsulot va miqdor").closest("li")).toHaveAttribute(
      "aria-current",
      "step",
    );
    expect(screen.queryByLabelText("Narx turi")).not.toBeInTheDocument();
    expect(screen.queryByText("Sotuv chegirmasi")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sotuvni yakunlash" })).not.toBeInTheDocument();
  });

  it("shows only products from the newly chosen category", async () => {
    setAccessToken("tok");
    const drink = {
      ...product,
      id: "p2",
      name: "Coca-Cola 1.5L",
      sku: "CC-15",
      barcode: "4780000001015",
      category: { id: "cat-drinks", name: "Ichimliklar" },
    };
    const fetchMock = buildFetchMock({
      productsByCategory: {
        "cat-food": [product],
        "cat-drinks": [drink],
        none: [],
      },
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();

    await user.click(await screen.findByRole("button", { name: "Oziq-ovqat" }));
    expect(await screen.findByRole("button", { name: "Shakar 1kg" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Coca-Cola 1.5L" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Ichimliklar" }));
    expect(await screen.findByRole("button", { name: "Coca-Cola 1.5L" })).toBeInTheDocument();
    expect(screen.getByText("Tanlangan kategoriya: Ichimliklar")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Shakar 1kg" })).not.toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url]) => String(url).includes("category_id=cat-drinks")),
    ).toBe(true);

    await user.click(screen.getByRole("button", { name: "Kategoriyasiz" }));
    expect(await screen.findByText("Bu kategoriyada mahsulot yo'q")).toBeInTheDocument();
    expect(screen.getByText("Tanlangan kategoriya: Kategoriyasiz")).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url]) => String(url).includes("category_id=none")),
    ).toBe(true);
  });

  it("shows the empty-category state with a link to add a product", async () => {
    setAccessToken("tok");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: string | URL) => {
        const url = String(input);
        if (url.startsWith("/api/v1/categories")) {
          return jsonResponse({ data: [{ id: "cat-empty", name: "Bo'sh kategoriya" }] });
        }
        if (url.startsWith("/api/v1/products")) {
          return jsonResponse({
            data: [],
            page: { next_cursor: null, has_more: false },
          });
        }
        if (url.startsWith("/api/v1/stock")) {
          return jsonResponse({ data: [] });
        }
        if (url.startsWith("/api/v1/customers")) {
          return jsonResponse({ data: [] });
        }
        throw new Error(`unexpected request: ${url}`);
      }),
    );

    renderPage();

    await userEvent.click(await screen.findByRole("button", { name: "Bo'sh kategoriya" }));
    expect(await screen.findByText("Bu kategoriyada mahsulot yo'q")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Yangi mahsulot" })).toBeInTheDocument();
  });

  it("walks product, payment and optional-customer steps and sends a retail sale", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock();
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();

    await addFoodProduct(user);
    const quantityInput = screen.getByLabelText("Sotilayotgan pachkalar soni");
    await user.clear(quantityInput);
    await user.type(quantityInput, "2");
    expect(screen.getByLabelText("Chegirma")).toBeInTheDocument();
    expect(screen.queryByLabelText("To'lov summasi")).not.toBeInTheDocument();

    await advanceToPayment(user);
    expect(screen.getByText("To'lov va chegirmalar").closest("li")).toHaveAttribute(
      "aria-current",
      "step",
    );
    expect(screen.getByLabelText("To'lov summasi")).toHaveValue("24.000,00");
    expect(screen.getByText("Chegirmalar")).toBeInTheDocument();
    expect(screen.getAllByText("24 000 so'm").length).toBeGreaterThan(0);
    expect(screen.queryByText("Sotuv chegirmasi")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Keyingi" })).toHaveAttribute("type", "button");

    await advanceToCustomer(user);
    expect(screen.getByText("Mijozni tanlang (ixtiyoriy)")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Mijoz tanlanmagan (chakana)" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sotuvni yakunlash" })).toHaveAttribute(
      "type",
      "submit",
    );
    await user.click(screen.getByRole("button", { name: "Sotuvni yakunlash" }));

    expect(await screen.findByText(/Sotuv yakunlandi/)).toBeInTheDocument();
    expect(await screen.findByText("SavdoOS Demo")).toBeInTheDocument();
    expect(screen.getByText("Ichki kvitansiya")).toBeInTheDocument();

    const calls = postCalls(fetchMock);
    expect(calls).toHaveLength(1);
    const [url, init] = calls[0]!;
    expect(url).toBe("/api/v1/sales");
    const headers = init.headers as Record<string, string>;
    const operationId = headers["Idempotency-Key"];
    expect(operationId).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i,
    );
    const body = JSON.parse(String(init.body));
    expect(body.operation_id).toBe(operationId);
    expect(body.customer_id).toBeNull();
    expect(body.sale_type).toBe("retail");
    expect(body.sale_discount).toBeUndefined();
    expect(body.items).toEqual([
      {
        product_id: "p1",
        quantity: "2",
        pricing_mode: "retail",
        custom_price: null,
        discount: null,
      },
    ]);
    expect(body.payments).toEqual([{ method: "cash", amount: "24000.00" }]);
  });

  it("sends the selected color and pack template with a sale", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock({
      variantsByProduct: {
        p1: [{ id: "v1", product: "p1", color: "Qora" }],
      },
      templatesByVariant: {
        v1: [
          {
            id: "pt1",
            variant: "v1",
            name: "Standart",
            composition: [
              { size: 36, pairs: 2 },
              { size: 37, pairs: 3 },
            ],
          },
        ],
      },
      stockRows: [
        {
          id: "b1",
          product: { id: "p1", name: "Shakar 1kg", pack_size: 10 },
          variant: { id: "v1", color: "Qora" },
          pack_template: { id: "pt1", name: "Standart" },
          location_name: "Asosiy ombor",
          quantity: "2.000",
        },
      ],
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await addFoodProduct(user);

    await user.selectOptions(await screen.findByLabelText("Rang"), "v1");
    const templateSelect = await screen.findByLabelText("Pachka tarkibi");
    await waitFor(() => expect(templateSelect).toBeEnabled());
    await user.selectOptions(templateSelect, "pt1");
    await advanceToPayment(user);
    await advanceToCustomer(user);
    await user.click(screen.getByRole("button", { name: "Sotuvni yakunlash" }));

    expect(await screen.findByText(/Sotuv yakunlandi/)).toBeInTheDocument();
    const [, init] = postCalls(fetchMock)[0]!;
    const body = JSON.parse(String(init.body));
    expect(body.items[0]).toMatchObject({
      product_id: "p1",
      variant_id: "v1",
      pack_template_id: "pt1",
      quantity: "1",
    });
  });

  it("keeps the line discount in the cart and shows it in the discounts step", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock();
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await addFoodProduct(user);
    await user.selectOptions(screen.getByLabelText("Chegirma"), "percent");
    await user.type(screen.getByLabelText("Chegirma qiymati"), "10");

    expect(screen.getByText("10 800 so'm")).toBeInTheDocument();
    await advanceToPayment(user);
    expect(screen.getByText("Chegirmalar")).toBeInTheDocument();
    expect(screen.getByText("Jami chegirma")).toBeInTheDocument();
    expect(screen.getAllByText("−1 200 so'm").length).toBeGreaterThanOrEqual(2);

    await advanceToCustomer(user);
    await user.click(screen.getByRole("button", { name: "Sotuvni yakunlash" }));
    await screen.findByText(/Sotuv yakunlandi/);

    const calls = postCalls(fetchMock);
    expect(calls).toHaveLength(1);
    const body = JSON.parse(String(calls[0]![1].body));
    expect(body.items[0].discount).toEqual({ type: "percent", value: "10" });
    expect(body.sale_discount).toBeUndefined();
  });

  it("reuses the same operation_id when retrying a failed sale", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock({
      onSalePost: (attempt) => {
        if (attempt === 1) throw new Error("network down");
        return jsonResponse({ data: saleDetail }, 201);
      },
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await addFoodProduct(user);
    await advanceToPayment(user);
    await advanceToCustomer(user);
    await user.click(screen.getByRole("button", { name: "Sotuvni yakunlash" }));

    expect(await screen.findByText("Xatolik yuz berdi")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sotuvni yakunlash" }));
    expect(await screen.findByText(/Sotuv yakunlandi/)).toBeInTheDocument();

    const calls = postCalls(fetchMock);
    expect(calls).toHaveLength(2);
    const firstKey = (calls[0]![1].headers as Record<string, string>)["Idempotency-Key"];
    const secondKey = (calls[1]![1].headers as Record<string, string>)["Idempotency-Key"];
    expect(firstKey).toBeTruthy();
    expect(secondKey).toBe(firstKey);
    const secondBody = JSON.parse(String(calls[1]![1].body));
    expect(secondBody.operation_id).toBe(secondKey);
  });

  it("requires a customer when paying less than the total and allows choosing one", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock({ customers: [customer] });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await addFoodProduct(user);
    await advanceToPayment(user);
    const amountInput = screen.getByLabelText("To'lov summasi");
    await user.clear(amountInput);
    await user.type(amountInput, "5000");
    expect(amountInput).toHaveValue("5.000");

    expect(screen.getByText("5 000 so'm")).toBeInTheDocument();
    expect(screen.getByText("7 000 so'm")).toBeInTheDocument();

    await advanceToCustomer(user);
    expect(
      (await screen.findAllByText("Qarzga sotish uchun mijoz tanlang")).length,
    ).toBeGreaterThan(0);
    expect(screen.queryByText("Sotuv chegirmasi")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sotuvni yakunlash" }));
    expect(
      (await screen.findAllByText("Qarzga sotish uchun mijoz tanlang")).length,
    ).toBeGreaterThan(0);
    expect(postCalls(fetchMock)).toHaveLength(0);

    await waitFor(() =>
      expect(screen.getByRole("option", { name: /Ali Valiyev/ })).toBeInTheDocument(),
    );
    await user.selectOptions(screen.getByLabelText("Mijoz"), "c1");
    await user.click(screen.getByRole("button", { name: "Sotuvni yakunlash" }));
    await screen.findByText(/Sotuv yakunlandi/);

    const calls = postCalls(fetchMock);
    expect(calls).toHaveLength(1);
    const body = JSON.parse(String(calls[0]![1].body));
    expect(body.customer_id).toBe("c1");
    expect(body.payments).toEqual([{ method: "cash", amount: "5000.00" }]);
  });

  it("rejects fractional packs in the cart preview and does not advance or submit", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock();
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await addFoodProduct(user);
    const quantityInput = screen.getByLabelText("Sotilayotgan pachkalar soni");
    await user.clear(quantityInput);
    await user.type(quantityInput, "1.5");

    expect(
      screen.getAllByText("Miqdor musbat butun pachka bo'lishi kerak").length,
    ).toBeGreaterThan(0);
    await advanceToPayment(user);
    expect(screen.queryByLabelText("To'lov summasi")).not.toBeInTheDocument();
    expect(postCalls(fetchMock)).toHaveLength(0);

    await user.clear(quantityInput);
    await user.type(quantityInput, "0");
    expect(
      screen.getAllByText("Miqdor musbat butun pachka bo'lishi kerak").length,
    ).toBeGreaterThan(0);
    await advanceToPayment(user);
    expect(screen.queryByLabelText("To'lov summasi")).not.toBeInTheDocument();
    expect(postCalls(fetchMock)).toHaveLength(0);
  });

  it("allows selling exactly the available stock and blocks one more pack", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock({ stockByProduct: { p1: "10.000" } });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await addFoodProduct(user);
    const quantityInput = screen.getByLabelText("Sotilayotgan pachkalar soni");
    await user.clear(quantityInput);
    await user.type(quantityInput, "10");

    expect(screen.queryByText("Miqdor mavjud qoldiqdan katta")).not.toBeInTheDocument();
    await advanceToPayment(user);
    expect(screen.getByLabelText("To'lov summasi")).toHaveValue("120.000,00");
    expect(postCalls(fetchMock)).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Orqaga" }));
    const updatedQuantityInput = screen.getByLabelText("Sotilayotgan pachkalar soni");
    await user.clear(updatedQuantityInput);
    await user.type(updatedQuantityInput, "11");

    expect(screen.getByText("Miqdor mavjud qoldiqdan katta")).toBeInTheDocument();
    await advanceToPayment(user);
    expect(screen.queryByLabelText("To'lov summasi")).not.toBeInTheDocument();
    expect(screen.getAllByText("Miqdor mavjud qoldiqdan katta").length).toBeGreaterThan(0);
    expect(postCalls(fetchMock)).toHaveLength(0);
  });

  it("stops adding a product once the cart reaches its stock", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock({ stockByProduct: { p1: "10.000" } });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await user.click(await screen.findByRole("button", { name: "Oziq-ovqat" }));
    const productButton = await screen.findByRole("button", { name: "Shakar 1kg" });
    for (let attempt = 0; attempt < 10; attempt += 1) {
      await user.click(productButton);
    }

    expect(screen.getByLabelText("Sotilayotgan pachkalar soni")).toHaveValue("10");
    expect(productButton).toBeDisabled();
    expect(screen.getByText("Qoldiqning barchasi savatda")).toBeInTheDocument();

    await user.click(productButton);
    expect(screen.getByLabelText("Sotilayotgan pachkalar soni")).toHaveValue("10");
  });
});
