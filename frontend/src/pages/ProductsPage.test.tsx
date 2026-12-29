import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { setAccessToken } from "../lib/session";
import { ProductsPage } from "./ProductsPage";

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
  category: { id: "c1", name: "Oziq-ovqat" },
  cost_price: "9000.00",
  retail_price: "12000.00",
  wholesale_price: "11000.00",
  min_stock: "5.000",
  pack_size: 10,
  stock_quantity: "12.000",
  image: null,
  is_archived: false,
  price_tiers: [{ id: "t1", min_quantity: 10, price: "10500.00" }],
  created_at: "2026-12-16T10:00:00Z",
  updated_at: "2026-12-16T10:00:00Z",
};

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ProductsPage />
    </QueryClientProvider>,
  );
}

describe("ProductsPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessToken(null);
  });

  it("lists product details and shows pack size and min stock defaults outside additional details", async () => {
    setAccessToken("tok");
    const fetchMock = vi.fn(async (input: string | URL) => {
      const url = String(input);
      if (url.startsWith("/api/v1/categories")) {
        return jsonResponse({ data: [{ id: "c1", name: "Oziq-ovqat" }] });
      }
      if (url.startsWith("/api/v1/products")) {
        return jsonResponse({
          data: [product],
          page: { next_cursor: null, has_more: false },
        });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderPage();

    expect(await screen.findByText("Shakar 1kg")).toBeInTheDocument();
    expect(screen.getByText("12 000 so'm")).toBeInTheDocument();
    expect(screen.getByText("9 000 so'm")).toBeInTheDocument();
    expect(screen.getByText("Ombordagi pachka")).toBeInTheDocument();
    expect(screen.getByText("12 pachka")).toBeInTheDocument();
    expect(screen.getByText(/Ulgurji narx: 11 000 so'm/)).toBeInTheDocument();
    expect(screen.getByText(/Minimal qoldiq: 5 pachka/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Yangi mahsulot" }));
    expect(screen.getByLabelText("Nomi")).toBeInTheDocument();
    expect(screen.getByLabelText("Kategoriya")).toBeInTheDocument();
    expect(screen.getByLabelText("Tannarx")).toBeInTheDocument();
    expect(screen.getByLabelText("Sotuv narxi")).toBeInTheDocument();
    expect(screen.getByLabelText("pachkalar soni")).toHaveValue("0");
    expect(screen.getByText("Omborga qo'shiladigan boshlang'ich qoldiq")).toBeInTheDocument();
    expect(screen.queryByLabelText("O'lchov birligi")).not.toBeInTheDocument();
    expect(screen.getByText("Qo'shimcha ma'lumotlar")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mahsulotni saqlash" })).toBeInTheDocument();

    const packInput = screen.getByLabelText("pachka hajmi");
    expect(packInput).toHaveValue("6");
    expect(packInput.closest("details")).toBeNull();
    expect(screen.getByText("Bir pachka ichida nechta mahsulot bor")).toBeInTheDocument();
    const minStockInput = screen.getByLabelText("Minimal qoldiq");
    expect(minStockInput).toHaveValue("5");
    expect(minStockInput.closest("details")).toBeNull();
    expect(screen.getByText("5 pachka")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Ulgurji pog'onalar/ }));
    expect(await screen.findByText(/10\+ pachka/)).toBeInTheDocument();
  });

  it("sends category, prices, starting packs, pack size and min stock when creating a product", async () => {
    setAccessToken("tok");
    const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/api/v1/categories")) {
        return jsonResponse({ data: [{ id: "c1", name: "Oziq-ovqat" }] });
      }
      if (url === "/api/v1/products" && init?.method === "POST") {
        return jsonResponse(
          {
            data: {
              ...product,
              name: "Shakar 10 pachka",
              category: { id: "c1", name: "Oziq-ovqat" },
              pack_size: 10,
              stock_quantity: "10.000",
            },
          },
          201,
        );
      }
      if (url.startsWith("/api/v1/products")) {
        return jsonResponse({
          data: [product],
          page: { next_cursor: null, has_more: false },
        });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await screen.findByText("Shakar 1kg");
    await user.click(screen.getByRole("button", { name: "Yangi mahsulot" }));
    await user.type(screen.getByLabelText("Nomi"), "Shakar 10 pachka");
    await user.selectOptions(screen.getByLabelText("Kategoriya"), "c1");

    const costInput = screen.getByLabelText("Tannarx");
    await user.clear(costInput);
    await user.type(costInput, "9000.50");
    expect(costInput).toHaveValue("9.000,50");
    const retailInput = screen.getByLabelText("Sotuv narxi");
    await user.clear(retailInput);
    await user.type(retailInput, "12000");
    expect(retailInput).toHaveValue("12.000");
    const initialInput = screen.getByLabelText("pachkalar soni");
    await user.clear(initialInput);
    await user.type(initialInput, "10");

    const packInput = screen.getByLabelText("pachka hajmi");
    expect(packInput).toHaveValue("6");
    await user.clear(packInput);
    await user.type(packInput, "10");
    await user.click(screen.getByRole("button", { name: "Mahsulotni saqlash" }));

    await waitFor(() => {
      const post = fetchMock.mock.calls.find(
        ([url, init]) =>
          String(url) === "/api/v1/products" &&
          (init as RequestInit | undefined)?.method === "POST",
      );
      expect(post).toBeDefined();
      if (!post) return;
      const body = JSON.parse(String((post[1] as RequestInit).body));
      expect(body.name).toBe("Shakar 10 pachka");
      expect(body.category_id).toBe("c1");
      expect(body.cost_price).toBe("9000.50");
      expect(body.retail_price).toBe("12000");
      expect(body.initial_quantity).toBe("10");
      expect(body.pack_size).toBe(10);
      expect(body.min_stock).toBe("5");
      expect(body.unit_id).toBeUndefined();
    });
  });

  it("shows the uploaded product image after the image POST succeeds", async () => {
    setAccessToken("tok");
    let uploadedImageUrl: string | null = null;
    const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/api/v1/categories")) {
        return jsonResponse({ data: [{ id: "c1", name: "Oziq-ovqat" }] });
      }
      if (url === "/api/v1/products/p1/image" && init?.method === "POST") {
        uploadedImageUrl = "/media/products/shakar.png";
        return jsonResponse({ data: { ...product, image: uploadedImageUrl } });
      }
      if (url.startsWith("/api/v1/products")) {
        return jsonResponse({
          data: [{ ...product, image: uploadedImageUrl }],
          page: { next_cursor: null, has_more: false },
        });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await screen.findByText("Shakar 1kg");
    expect(screen.queryByRole("img", { name: "Shakar 1kg" })).not.toBeInTheDocument();

    const file = new File([new Uint8Array([137, 80, 78, 71])], "shakar.png", {
      type: "image/png",
    });
    await user.upload(screen.getByLabelText("Rasm yuklash"), file);

    const image = await screen.findByRole("img", { name: "Shakar 1kg" });
    expect(image).toHaveAttribute("src", "/media/products/shakar.png");

    const post = fetchMock.mock.calls.find(
      ([url, init]) =>
        String(url) === "/api/v1/products/p1/image" &&
        (init as RequestInit | undefined)?.method === "POST",
    );
    expect(post).toBeDefined();
    if (!post) return;
    const sentBody = (post[1] as RequestInit).body as FormData;
    expect(sentBody).toBeInstanceOf(FormData);
    expect(sentBody.get("image")).toBe(file);
  });

  it("rejects negative, fractional or non-numeric starting packs before submit", async () => {
    setAccessToken("tok");
    const fetchMock = vi.fn(async (input: string | URL, _init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/api/v1/categories")) {
        return jsonResponse({ data: [] });
      }
      if (url.startsWith("/api/v1/products")) {
        return jsonResponse({
          data: [product],
          page: { next_cursor: null, has_more: false },
        });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await screen.findByText("Shakar 1kg");
    await user.click(screen.getByRole("button", { name: "Yangi mahsulot" }));
    await user.type(screen.getByLabelText("Nomi"), "Sinov");
    const initialInput = screen.getByLabelText("pachkalar soni");

    for (const invalid of ["-1", "1.5", "abc"]) {
      await user.clear(initialInput);
      await user.type(initialInput, invalid);
      await user.click(screen.getByRole("button", { name: "Mahsulotni saqlash" }));
      expect(
        await screen.findByText("pachkalar soni noldan katta yoki teng butun son bo'lishi kerak"),
      ).toBeInTheDocument();
    }

    const posted = fetchMock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === "POST",
    );
    expect(posted).toHaveLength(0);
  });

  it("rejects fractional or zero pack size and min stock before submit", async () => {
    setAccessToken("tok");
    const fetchMock = vi.fn(async (input: string | URL, _init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/api/v1/categories")) {
        return jsonResponse({ data: [] });
      }
      if (url.startsWith("/api/v1/products")) {
        return jsonResponse({
          data: [product],
          page: { next_cursor: null, has_more: false },
        });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPage();
    await screen.findByText("Shakar 1kg");
    await user.click(screen.getByRole("button", { name: "Yangi mahsulot" }));
    await user.type(screen.getByLabelText("Nomi"), "Sinov");
    const packInput = screen.getByLabelText("pachka hajmi");

    for (const invalid of ["0", "1.5", "-2", "abc"]) {
      await user.clear(packInput);
      await user.type(packInput, invalid);
      await user.click(screen.getByRole("button", { name: "Mahsulotni saqlash" }));
      expect(
        await screen.findByText("pachka hajmi musbat butun son bo'lishi kerak"),
      ).toBeInTheDocument();
    }

    await user.clear(packInput);
    await user.type(packInput, "10");
    const minStockInput = screen.getByLabelText("Minimal qoldiq");
    await user.clear(minStockInput);
    await user.type(minStockInput, "2.5");
    await user.click(screen.getByRole("button", { name: "Mahsulotni saqlash" }));
    expect(
      await screen.findByText("Minimal qoldiq manfiy bo'lmagan butun pachka bo'lishi kerak"),
    ).toBeInTheDocument();

    const posted = fetchMock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === "POST",
    );
    expect(posted).toHaveLength(0);
  });

  it("shows the empty state when the catalog has no products", async () => {
    setAccessToken("tok");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: string | URL) => {
        const url = String(input);
        if (url.startsWith("/api/v1/categories")) {
          return jsonResponse({ data: [] });
        }
        if (url.startsWith("/api/v1/products")) {
          return jsonResponse({
            data: [],
            page: { next_cursor: null, has_more: false },
          });
        }
        throw new Error(`unexpected request: ${url}`);
      }),
    );

    renderPage();

    expect(await screen.findByText("Mahsulot topilmadi")).toBeInTheDocument();
  });
});
