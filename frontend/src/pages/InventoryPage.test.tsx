import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { setAccessToken } from "../lib/session";
import { InventoryPage } from "./InventoryPage";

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

const stockProduct = {
  id: "p1",
  name: "Shakar 1kg",
  pack_size: 10,
};

const adjustmentCalls: Array<{ url: string; init: RequestInit }> = [];

function buildFetchMock(options: { movementResponder?: (url: string) => unknown } = {}) {
  return vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    if (url.startsWith("/api/v1/products")) {
      return jsonResponse({
        data: [product],
        page: { next_cursor: null, has_more: false },
      });
    }
    if (url.startsWith("/api/v1/stock/low")) {
      return jsonResponse({
        data: [
          {
            id: "p1",
            name: "Shakar 1kg",
            pack_size: 10,
            min_stock: "5.000",
            stock_quantity: "3.000",
          },
        ],
      });
    }
    if (url.startsWith("/api/v1/stock/movements")) {
      if (options.movementResponder) return jsonResponse(options.movementResponder(url));
      return jsonResponse({ data: [], page: { next_cursor: null, has_more: false } });
    }
    if (url.startsWith("/api/v1/stock/adjustments") && method === "POST") {
      adjustmentCalls.push({ url, init: init as RequestInit });
      return jsonResponse(
        {
          data: {
            id: "m1",
            product: stockProduct,
            location_name: "Asosiy ombor",
            quantity_delta: "-2.000",
            movement_type: "adjustment",
            reason_code: "damage",
            reference_type: "",
            reference_id: null,
            unit_cost: null,
            note: "",
            created_at: "2026-12-18T10:00:00Z",
          },
        },
        201,
      );
    }
    if (url.startsWith("/api/v1/stock")) {
      return jsonResponse({
        data: [
          {
            id: "b1",
            product: stockProduct,
            location_name: "Asosiy ombor",
            quantity: "10.000",
          },
        ],
      });
    }
    throw new Error(`unexpected request: ${method} ${url}`);
  });
}

function movement(
  id: string,
  name: string,
  quantityDelta: string,
  movementType: string,
) {
  return {
    id,
    product: { id: "p1", name, pack_size: 10 },
    location_name: "Asosiy ombor",
    quantity_delta: quantityDelta,
    movement_type: movementType,
    reason_code: "",
    reference_type: "",
    reference_id: null,
    unit_cost: null,
    note: "",
    created_at: "2026-12-18T10:00:00Z",
  };
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <InventoryPage />
    </QueryClientProvider>,
  );
}

describe("InventoryPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessToken(null);
    adjustmentCalls.length = 0;
  });

  it("shows stock in pachka and rejects fractional or zero adjustments", async () => {
    setAccessToken("tok");
    const fetchMock = buildFetchMock();
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();

    expect(await screen.findByText("Minimal: 5 pachka")).toBeInTheDocument();
    expect(await screen.findByText("10 pachka")).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Mahsulot"), "p1");
    const deltaInput = screen.getByLabelText("Miqdor o'zgarishi (+/-) (pachka)");

    for (const invalid of ["1.5", "0", "abc"]) {
      await user.clear(deltaInput);
      await user.type(deltaInput, invalid);
      await user.click(screen.getByRole("button", { name: "Tuzatishni saqlash" }));
      expect(
        await screen.findByText("Miqdor o'zgarishi noldan farqli butun pachka bo'lishi kerak"),
      ).toBeInTheDocument();
    }
    expect(adjustmentCalls).toHaveLength(0);

    await user.clear(deltaInput);
    await user.type(deltaInput, "-2000");
    expect(deltaInput).toHaveValue("-2.000");
    await user.click(screen.getByRole("button", { name: "Tuzatishni saqlash" }));

    await waitFor(() => expect(adjustmentCalls).toHaveLength(1));
    const body = JSON.parse(String(adjustmentCalls[0]!.init.body));
    expect(body).toEqual({
      product_id: "p1",
      quantity_delta: "-2000",
      reason_code: "damage",
      note: "",
    });
  });

  it("orders stock before adjustment and paginates movement history", async () => {
    setAccessToken("tok");
    const firstPage = {
      data: [movement("m1", "Birinchi harakat mahsuloti", "5.000", "initial")],
      page: { next_cursor: "cursor-2", has_more: true },
    };
    const secondPage = {
      data: [movement("m2", "Ikkinchi harakat mahsuloti", "-2.000", "adjustment")],
      page: { next_cursor: null, has_more: false },
    };
    const movementRequests: string[] = [];
    const fetchMock = buildFetchMock({
      movementResponder: (url) => {
        movementRequests.push(url);
        return url.includes("cursor=cursor-2") ? secondPage : firstPage;
      },
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();

    expect(await screen.findByText("Birinchi harakat mahsuloti")).toBeInTheDocument();
    const headings = screen
      .getAllByRole("heading", { level: 2 })
      .map((heading) => heading.textContent);
    expect(headings.indexOf("Kam qolgan mahsulotlar")).toBeLessThan(
      headings.indexOf("Qoldiqlar"),
    );
    expect(headings.indexOf("Qoldiqlar")).toBeLessThan(
      headings.indexOf("Qoldiqni tuzatish"),
    );
    expect(headings.indexOf("Qoldiqni tuzatish")).toBeLessThan(
      headings.indexOf("Harakatlar tarixi"),
    );

    expect(movementRequests[0]).toContain("limit=10");
    expect(movementRequests[0]).not.toContain("cursor=");
    expect(screen.getByText("Sahifa 1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Oldingi" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Keyingi" })).toBeEnabled();

    await user.click(screen.getByRole("button", { name: "Keyingi" }));
    expect(await screen.findByText("Ikkinchi harakat mahsuloti")).toBeInTheDocument();
    expect(screen.queryByText("Birinchi harakat mahsuloti")).not.toBeInTheDocument();
    expect(screen.getByText("Sahifa 2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Oldingi" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Keyingi" })).toBeDisabled();
    expect(movementRequests.some((url) => url.includes("cursor=cursor-2"))).toBe(true);

    await user.click(screen.getByRole("button", { name: "Oldingi" }));
    expect(await screen.findByText("Birinchi harakat mahsuloti")).toBeInTheDocument();
    expect(screen.getByText("Sahifa 1")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Keyingi" }));
    await screen.findByText("Ikkinchi harakat mahsuloti");
    await user.selectOptions(screen.getByLabelText("Harakat turi"), "purchase");
    expect(await screen.findByText("Birinchi harakat mahsuloti")).toBeInTheDocument();
    expect(screen.getByText("Sahifa 1")).toBeInTheDocument();
    const filteredRequest = movementRequests[movementRequests.length - 1];
    expect(filteredRequest).toContain("type=purchase");
    expect(filteredRequest).not.toContain("cursor=");
  });
});
