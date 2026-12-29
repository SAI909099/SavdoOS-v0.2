import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  addSalePayment,
  apiRequest,
  createAdjustment,
  createSale,
  deletePriceTier,
  fetchHealth,
  listProducts,
  listSales,
  requireAccessToken,
  reversePayment,
} from "./api";
import { getAccessToken, setAccessToken } from "./session";

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

afterEach(() => {
  vi.unstubAllGlobals();
  setAccessToken(null);
  window.localStorage.clear();
});

describe("apiRequest", () => {
  it("unwraps the data envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse({
          data: { status: "ok", version: "0.1.0", checks: {} },
        }),
      ),
    );

    await expect(fetchHealth()).resolves.toEqual({
      status: "ok",
      version: "0.1.0",
      checks: {},
    });
  });

  it("turns the error envelope into an ApiError with a stable code", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(
          {
            error: {
              code: "auth_expired",
              message: "Sessiya tugagan",
              details: {},
              request_id: "req_1",
            },
          },
          401,
        ),
      ),
    );

    await expect(apiRequest("/me")).rejects.toMatchObject({
      name: "ApiError",
      code: "auth_expired",
      status: 401,
      requestId: "req_1",
    } satisfies Partial<ApiError>);
  });

  it("rejects a successful response without a data envelope", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({})));

    await expect(apiRequest("/me")).rejects.toMatchObject({
      code: "invalid_response",
    });
  });

  it("returns the page metadata for paginated resources", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        data: [{ id: "p1", name: "Shakar 1kg" }],
        page: { next_cursor: "abc", has_more: true },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    setAccessToken("tok-1");

    const page = await listProducts("tok-1", {
      q: "shakar",
      low_stock: true,
      include_archived: false,
      limit: 50,
    });

    expect(page.items).toEqual([{ id: "p1", name: "Shakar 1kg" }]);
    expect(page.page).toEqual({ next_cursor: "abc", has_more: true });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/products?q=shakar&low_stock=true&limit=50");
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer tok-1");
  });

  it("sends JSON mutations with the bearer token", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ data: { id: "m1", movement_type: "adjustment" } }),
    );
    vi.stubGlobal("fetch", fetchMock);
    setAccessToken("tok-2");

    await createAdjustment("tok-2", {
      product_id: "p1",
      quantity_delta: "-2.000",
      reason_code: "damage",
      note: "Yorilgan",
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/stock/adjustments");
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
    expect(JSON.parse(String(init.body))).toEqual({
      product_id: "p1",
      quantity_delta: "-2.000",
      reason_code: "damage",
      note: "Yorilgan",
    });
  });

  it("handles an empty 204 response (tier delete)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 204,
        json: async () => {
          throw new SyntaxError("no body");
        },
      } as unknown as Response),
    );

    await expect(deletePriceTier("tok-3", "p1", "t1")).resolves.toBeUndefined();
  });

  it("fails fast when a protected call has no in-memory access token", () => {
    expect(() => requireAccessToken()).toThrowError(ApiError);
  });

  it("sends the idempotency key for sale creation and payments", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ data: { id: "s1", dedupe: false } }, 201),
    );
    vi.stubGlobal("fetch", fetchMock);

    const operationId = "11111111-1111-4111-8111-111111111111";
    await createSale("tok", operationId, {
      operation_id: operationId,
      items: [{ product_id: "p1", quantity: "1.000", pricing_mode: "retail" }],
      payments: [{ method: "cash", amount: "12000.00" }],
    });

    const [saleUrl, saleInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(saleUrl).toBe("/api/v1/sales");
    expect(saleInit.method).toBe("POST");
    expect((saleInit.headers as Record<string, string>)["Idempotency-Key"]).toBe(operationId);

    fetchMock.mockClear();
    fetchMock.mockResolvedValue(
      jsonResponse({ data: { id: "s1", dedupe: false } }, 201),
    );
    const paymentId = "22222222-2222-4222-8222-222222222222";
    await addSalePayment("tok", "s1", paymentId, {
      operation_id: paymentId,
      method: "card",
      amount: "5000.00",
    });

    const [payUrl, payInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(payUrl).toBe("/api/v1/sales/s1/payments");
    expect((payInit.headers as Record<string, string>)["Idempotency-Key"]).toBe(paymentId);
    expect(JSON.parse(String(payInit.body))).toEqual({
      operation_id: paymentId,
      method: "card",
      amount: "5000.00",
    });
  });

  it("builds sale list filters and payment reversal payloads", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({
          data: [],
          page: { next_cursor: null, has_more: false },
        }),
      )
      .mockResolvedValueOnce(jsonResponse({ data: { id: "pay2" } }, 201));
    vi.stubGlobal("fetch", fetchMock);

    await listSales("tok", {
      from: "2026-12-01",
      to: "2026-12-17",
      status: "completed",
      customer_id: "c1",
      q: "S-00001",
      limit: 20,
    });

    const [listUrl] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(listUrl).toBe(
      "/api/v1/sales?from=2026-12-01&to=2026-12-17&status=completed&customer_id=c1&q=S-00001&limit=20",
    );

    await reversePayment("tok", "pay1", "Xato to'lov");
    const [reverseUrl, reverseInit] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(reverseUrl).toBe("/api/v1/payments/pay1/reverse");
    expect(JSON.parse(String(reverseInit.body))).toEqual({ reason: "Xato to'lov" });
  });

  it("refreshes an expired access token once and retries the request", async () => {
    window.localStorage.setItem("savdoos.refresh", "refresh-1");
    setAccessToken("old-access");
    const expired = {
      error: {
        code: "auth_required",
        message: "So'rov bajarilmadi",
        details: {},
        request_id: "req_expired",
      },
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(expired, 401))
      .mockResolvedValueOnce(
        jsonResponse({ data: { access: "new-access", refresh: "refresh-2" } }),
      )
      .mockResolvedValueOnce(jsonResponse({ data: { ok: true } }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiRequest<{ ok: boolean }>("/me", { accessToken: getAccessToken() }),
    ).resolves.toEqual({ ok: true });

    expect(fetchMock).toHaveBeenCalledTimes(3);
    const [firstUrl, firstInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    const [refreshUrl, refreshInit] = fetchMock.mock.calls[1] as [string, RequestInit];
    const [retryUrl, retryInit] = fetchMock.mock.calls[2] as [string, RequestInit];
    expect(firstUrl).toBe("/api/v1/me");
    expect((firstInit.headers as Record<string, string>).Authorization).toBe("Bearer old-access");
    expect(refreshUrl).toBe("/api/v1/auth/refresh");
    expect(refreshInit.method).toBe("POST");
    expect(JSON.parse(String(refreshInit.body))).toEqual({ refresh: "refresh-1" });
    expect(retryUrl).toBe("/api/v1/me");
    expect((retryInit.headers as Record<string, string>).Authorization).toBe(
      "Bearer new-access",
    );
    expect(getAccessToken()).toBe("new-access");
    expect(window.localStorage.getItem("savdoos.refresh")).toBe("refresh-2");
  });

  it("shares one refresh call between concurrent expired requests", async () => {
    window.localStorage.setItem("savdoos.refresh", "refresh-1");
    setAccessToken("old-access");
    const expired = {
      error: {
        code: "auth_required",
        message: "So'rov bajarilmadi",
        details: {},
        request_id: "req_expired",
      },
    };
    let refreshCalls = 0;
    const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        refreshCalls += 1;
        await new Promise((resolve) => setTimeout(resolve, 10));
        return jsonResponse({ data: { access: "new-access", refresh: "refresh-2" } });
      }
      const headers = (init?.headers ?? {}) as Record<string, string>;
      const authorization = headers.Authorization;
      if (authorization === "Bearer old-access") return jsonResponse(expired, 401);
      return jsonResponse({ data: { url } });
    });
    vi.stubGlobal("fetch", fetchMock);
    const oldAccess = getAccessToken();

    const [first, second] = await Promise.all([
      apiRequest<{ url: string }>("/first", { accessToken: oldAccess }),
      apiRequest<{ url: string }>("/second", { accessToken: oldAccess }),
    ]);

    expect(refreshCalls).toBe(1);
    expect(first).toEqual({ url: "/api/v1/first" });
    expect(second).toEqual({ url: "/api/v1/second" });
    expect(getAccessToken()).toBe("new-access");
  });

  it("clears a rejected refresh session instead of retrying forever", async () => {
    window.localStorage.setItem("savdoos.refresh", "bad-refresh");
    setAccessToken("old-access");
    const expired = {
      error: {
        code: "auth_required",
        message: "So'rov bajarilmadi",
        details: {},
        request_id: "req_expired",
      },
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(expired, 401))
      .mockResolvedValueOnce(
        jsonResponse(
          {
            error: {
              code: "auth_expired",
              message: "Sessiya tugagan",
              details: {},
              request_id: "req_refresh",
            },
          },
          401,
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiRequest("/me", { accessToken: getAccessToken() }),
    ).rejects.toMatchObject({ status: 401 });

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(getAccessToken()).toBeNull();
    expect(window.localStorage.getItem("savdoos.refresh")).toBeNull();
  });
});
