/**
 * API client. One place that knows the base path, the error envelope and the
 * "backend is authoritative" rule (docs/API.md §2).
 */
import {
  AUTH_EXPIRED_EVENT,
  clearSession,
  getAccessToken,
  loadRefreshToken,
  saveSession,
} from "./session";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details: unknown;
    request_id: string;
  };
}

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly requestId?: string;

  constructor(code: string, message: string, status: number, requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.requestId = requestId;
  }
}

export interface HealthCheck {
  ok: boolean;
  latency_ms?: number;
  error?: string;
}

export interface HealthPayload {
  status: "ok" | "degraded";
  version: string;
  checks: Record<string, HealthCheck>;
}

export interface AuthUser {
  id: string;
  telegram_id: number | null;
  first_name: string;
  last_name: string;
  phone: string;
  language: string;
}

export type ShopRole = "owner" | "manager" | "cashier";

export interface ShopSummary {
  id: string;
  name: string;
  role: ShopRole;
}

export interface AuthPayload {
  access: string;
  refresh: string;
  user: AuthUser;
  shop: ShopSummary | null;
  onboarding_required: boolean;
}

export interface MePayload {
  user: AuthUser;
  shop: ShopSummary | null;
  onboarding_required: boolean;
}

export interface TokenPair {
  access: string;
  refresh: string;
}

export interface AuthMethods {
  telegram: boolean;
  dev_login_enabled: boolean;
}

export interface PageInfo {
  next_cursor: string | null;
  has_more: boolean;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  accessToken?: string | null;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  skipAuthRefresh?: boolean;
}

function isErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== "object" || value === null) return false;
  return "error" in value;
}

let refreshInFlight: Promise<string | null> | null = null;

async function fetchWithRefresh(
  url: string,
  accessToken: string | null | undefined,
  buildInit: (token: string | null | undefined) => RequestInit,
  allowRefresh: boolean,
): Promise<Response> {
  const send = (token: string | null | undefined) => fetch(url, buildInit(token));
  let response = await send(accessToken);
  if (response.status !== 401 || !accessToken || !allowRefresh) return response;

  // If another concurrent request already refreshed while this one was in
  // flight, reuse the newer token instead of rotating the refresh token again.
  const current = getAccessToken();
  const nextToken =
    current && current !== accessToken ? current : await refreshAccessToken();
  if (!nextToken) return response;
  response = await send(nextToken);
  return response;
}

async function requestEnvelope(
  path: string,
  options: RequestOptions = {},
): Promise<Record<string, unknown>> {
  const isFormData = options.body instanceof FormData;
  const response = await fetchWithRefresh(
    `${API_BASE}${path}`,
    options.accessToken,
    (accessToken) => {
      const headers: Record<string, string> = {
        Accept: "application/json",
        ...(options.headers ?? {}),
      };
      if (options.body !== undefined && !isFormData) {
        headers["Content-Type"] = "application/json";
      }
      if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
      return {
        method: options.method ?? "GET",
        headers,
        body:
          options.body === undefined
            ? undefined
            : isFormData
              ? (options.body as FormData)
              : JSON.stringify(options.body),
        signal: options.signal,
      };
    },
    !options.skipAuthRefresh,
  );

  if (response.status === 204) {
    return { data: null };
  }
  const body: unknown = await response.json().catch(() => null);

  if (isErrorBody(body)) {
    throw new ApiError(
      body.error.code,
      body.error.message,
      response.status,
      body.error.request_id,
    );
  }

  if (!response.ok) {
    throw new ApiError("http_error", "Server javobi noto'g'ri", response.status);
  }

  if (typeof body !== "object" || body === null || !("data" in body)) {
    throw new ApiError("invalid_response", "Server javobi noto'g'ri", response.status);
  }

  return body as Record<string, unknown>;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const body = await requestEnvelope(path, options);
  return body.data as T;
}

export async function apiRequestPage<T>(
  path: string,
  options: RequestOptions = {},
): Promise<{ items: T[]; page: PageInfo }> {
  const body = await requestEnvelope(path, options);
  const page = (body.page as PageInfo | undefined) ?? { next_cursor: null, has_more: false };
  return { items: body.data as T[], page };
}

/** Token for pages that are only rendered while authenticated. */
export function requireAccessToken(): string {
  const token = getAccessToken();
  if (!token) {
    throw new ApiError("auth_required", "Sessiya topilmadi", 401);
  }
  return token;
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthPayload> {
  return apiRequest<HealthPayload>("/health", { signal });
}

export function loginWithTelegram(initData: string): Promise<AuthPayload> {
  return apiRequest<AuthPayload>("/auth/telegram", {
    method: "POST",
    body: { init_data: initData },
  });
}

export function fetchAuthMethods(signal?: AbortSignal): Promise<AuthMethods> {
  return apiRequest<AuthMethods>("/auth/methods", { signal });
}

export function loginWithDev(): Promise<AuthPayload> {
  return apiRequest<AuthPayload>("/auth/dev", { method: "POST", body: {} });
}

export function refreshSession(refresh: string): Promise<TokenPair> {
  return apiRequest<TokenPair>("/auth/refresh", {
    method: "POST",
    body: { refresh },
    skipAuthRefresh: true,
  });
}

async function refreshAccessToken(): Promise<string | null> {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const refresh = await loadRefreshToken();
        if (!refresh) return null;
        const tokens = await refreshSession(refresh);
        await saveSession(tokens);
        return tokens.access;
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          await clearSession();
          window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
        }
        return null;
      } finally {
        refreshInFlight = null;
      }
    })();
  }
  return refreshInFlight;
}

export function fetchMe(accessToken: string): Promise<MePayload> {
  return apiRequest<MePayload>("/me", { accessToken });
}

export function createShop(accessToken: string, name: string): Promise<ShopSummary> {
  return apiRequest<ShopSummary>("/shop", {
    method: "POST",
    body: { name },
    accessToken,
  });
}

export function logoutRequest(accessToken: string): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>("/auth/logout", {
    method: "POST",
    accessToken,
  });
}

// --- Catalog -----------------------------------------------------------------

export interface Category {
  id: string;
  name: string;
}

export interface Supplier {
  id: string;
  name: string;
  phone: string;
}

export interface PriceTier {
  id: string;
  min_quantity: number;
  price: string;
}

export interface ProductVariant {
  id: string;
  product: string;
  color: string;
  sku: string;
  barcode: string;
  is_archived: boolean;
}

export interface PackCompositionLine {
  size: number;
  pairs: number;
}

export interface PackTemplate {
  id: string;
  variant: string;
  name: string;
  composition: PackCompositionLine[];
  is_locked: boolean;
}

export interface Product {
  id: string;
  name: string;
  sku: string;
  barcode: string;
  category: Category | null;
  cost_price: string;
  retail_price: string;
  wholesale_price: string;
  min_stock: string;
  pack_size: number;
  stock_quantity: string;
  image: string | null;
  is_archived: boolean;
  price_tiers: PriceTier[];
  created_at: string;
  updated_at: string;
}

export interface ProductPayload {
  name: string;
  category_id?: string | null;
  sku?: string;
  barcode?: string;
  cost_price?: string;
  retail_price?: string;
  wholesale_price?: string;
  min_stock?: string;
  pack_size?: number;
  initial_quantity?: string;
}

export interface ProductFilters {
  q?: string;
  barcode?: string;
  category_id?: string;
  low_stock?: boolean;
  include_archived?: boolean;
  limit?: number;
}

function queryString(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === "" || value === false) continue;
    search.set(key, String(value));
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

export function listCategories(accessToken: string, signal?: AbortSignal): Promise<Category[]> {
  return apiRequest<Category[]>("/categories", { accessToken, signal });
}

export function createCategory(accessToken: string, name: string): Promise<Category> {
  return apiRequest<Category>("/categories", {
    method: "POST",
    body: { name },
    accessToken,
  });
}

export function listSuppliers(accessToken: string): Promise<Supplier[]> {
  return apiRequest<Supplier[]>("/suppliers", { accessToken });
}

export function createSupplier(
  accessToken: string,
  payload: { name: string; phone?: string },
): Promise<Supplier> {
  return apiRequest<Supplier>("/suppliers", {
    method: "POST",
    body: payload,
    accessToken,
  });
}

export function listProducts(
  accessToken: string,
  filters: ProductFilters = {},
  signal?: AbortSignal,
): Promise<{ items: Product[]; page: PageInfo }> {
  const query = queryString({ ...filters, limit: filters.limit ?? 100 });
  return apiRequestPage<Product>(`/products${query}`, { accessToken, signal });
}

export function createProduct(accessToken: string, payload: ProductPayload): Promise<Product> {
  return apiRequest<Product>("/products", {
    method: "POST",
    body: payload,
    accessToken,
  });
}

export function listProductVariants(
  accessToken: string,
  productId: string,
  signal?: AbortSignal,
): Promise<ProductVariant[]> {
  return apiRequest<ProductVariant[]>(`/products/${productId}/variants`, {
    accessToken,
    signal,
  });
}

export function createProductVariant(
  accessToken: string,
  productId: string,
  payload: { color: string; sku?: string; barcode?: string },
): Promise<ProductVariant> {
  return apiRequest<ProductVariant>(`/products/${productId}/variants`, {
    method: "POST",
    body: payload,
    accessToken,
  });
}

export function listPackTemplates(
  accessToken: string,
  variantId: string,
  signal?: AbortSignal,
): Promise<PackTemplate[]> {
  return apiRequest<PackTemplate[]>(`/variants/${variantId}/pack-templates`, {
    accessToken,
    signal,
  });
}

export function createPackTemplate(
  accessToken: string,
  variantId: string,
  payload: { name: string; composition: PackCompositionLine[] },
): Promise<PackTemplate> {
  return apiRequest<PackTemplate>(`/variants/${variantId}/pack-templates`, {
    method: "POST",
    body: payload,
    accessToken,
  });
}

export function archiveProduct(accessToken: string, productId: string): Promise<Product> {
  return apiRequest<Product>(`/products/${productId}/archive`, {
    method: "POST",
    accessToken,
  });
}

export function unarchiveProduct(accessToken: string, productId: string): Promise<Product> {
  return apiRequest<Product>(`/products/${productId}/unarchive`, {
    method: "POST",
    accessToken,
  });
}

export function addPriceTier(
  accessToken: string,
  productId: string,
  payload: { min_quantity: number; price: string },
): Promise<PriceTier> {
  return apiRequest<PriceTier>(`/products/${productId}/tiers`, {
    method: "POST",
    body: payload,
    accessToken,
  });
}

export function deletePriceTier(
  accessToken: string,
  productId: string,
  tierId: string,
): Promise<void> {
  return apiRequest<null>(`/products/${productId}/tiers/${tierId}`, {
    method: "DELETE",
    accessToken,
  }).then(() => undefined);
}

export function uploadProductImage(
  accessToken: string,
  productId: string,
  file: File,
): Promise<Product> {
  const form = new FormData();
  form.append("image", file);
  return apiRequest<Product>(`/products/${productId}/image`, {
    method: "POST",
    body: form,
    accessToken,
  });
}

// --- Inventory ---------------------------------------------------------------

export interface StockProduct {
  id: string;
  name: string;
  pack_size: number;
}

export interface StockBalance {
  id: string;
  product: StockProduct;
  variant?: ProductVariant | null;
  pack_template?: PackTemplate | null;
  location_name: string;
  quantity: string;
}

export type MovementType = "initial" | "purchase" | "sale" | "return" | "adjustment";

export interface StockMovement {
  id: string;
  product: StockProduct;
  variant?: ProductVariant | null;
  pack_template?: PackTemplate | null;
  composition_snapshot?: PackCompositionLine[];
  location_name: string;
  quantity_delta: string;
  movement_type: MovementType;
  reason_code: string;
  reference_type: string;
  reference_id: string | null;
  unit_cost: string | null;
  note: string;
  created_at: string;
}

export interface LowStockItem {
  id: string;
  name: string;
  pack_size: number;
  min_stock: string;
  stock_quantity: string;
}

export interface StockMovementFilters {
  product_id?: string;
  type?: string;
  from?: string;
  to?: string;
  limit?: number;
  cursor?: string;
}

export function listStock(accessToken: string, signal?: AbortSignal): Promise<StockBalance[]> {
  return apiRequest<StockBalance[]>("/stock?limit=100", { accessToken, signal });
}

export function listLowStock(accessToken: string, signal?: AbortSignal): Promise<LowStockItem[]> {
  return apiRequest<LowStockItem[]>("/stock/low", { accessToken, signal });
}

export function listStockMovements(
  accessToken: string,
  filters: StockMovementFilters = {},
  signal?: AbortSignal,
): Promise<{ items: StockMovement[]; page: PageInfo }> {
  const query = queryString({ ...filters, limit: filters.limit ?? 50 });
  return apiRequestPage<StockMovement>(`/stock/movements${query}`, { accessToken, signal });
}

export function createAdjustment(
  accessToken: string,
  payload: {
    product_id: string;
    variant_id?: string | null;
    pack_template_id?: string | null;
    quantity_delta: string;
    reason_code: string;
    note?: string;
  },
): Promise<StockMovement> {
  return apiRequest<StockMovement>("/stock/adjustments", {
    method: "POST",
    body: payload,
    accessToken,
  });
}

export const ADJUSTMENT_REASONS = [
  "damage",
  "loss",
  "found",
  "recount",
  "expired",
  "other",
] as const;

export interface PurchaseItem {
  id: string;
  product: StockProduct;
  variant?: ProductVariant | null;
  pack_template?: PackTemplate | null;
  product_name: string;
  pack_size: number;
  composition_snapshot?: PackCompositionLine[];
  quantity: string;
  unit_cost: string;
  line_total: string;
}

export type PurchasePaymentMethod = "cash" | "card" | "transfer";

export interface PurchasePayment {
  id: string;
  amount: string;
  method: PurchasePaymentMethod;
  paid_at: string;
  created_at: string;
}

export interface Purchase {
  id: string;
  number: string;
  supplier: string | null;
  supplier_name: string | null;
  total_amount: string;
  paid_amount: string;
  outstanding: string;
  note: string;
  cost_updated: boolean;
  items: PurchaseItem[];
  payments: PurchasePayment[];
  created_at: string;
}

export interface PurchasePayload {
  supplier_id?: string | null;
  update_cost?: boolean;
  note?: string;
  paid_amount?: string;
  payment_method?: PurchasePaymentMethod;
  items: Array<{
    product_id: string;
    variant_id?: string | null;
    pack_template_id?: string | null;
    quantity: string;
    unit_cost: string;
  }>;
}

export function listPurchases(
  accessToken: string,
  signal?: AbortSignal,
): Promise<Purchase[]> {
  return apiRequest<Purchase[]>("/purchases?limit=100", { accessToken, signal });
}

export function createPurchase(
  accessToken: string,
  payload: PurchasePayload,
): Promise<Purchase> {
  return apiRequest<Purchase>("/purchases", {
    method: "POST",
    body: payload,
    accessToken,
  });
}

export function addPurchasePayment(
  accessToken: string,
  purchaseId: string,
  operationId: string,
  payload: { operation_id: string; amount: string; method: PurchasePaymentMethod },
): Promise<Purchase> {
  return apiRequest<Purchase>(`/purchases/${purchaseId}/payments`, {
    method: "POST",
    body: payload,
    accessToken,
    headers: { "Idempotency-Key": operationId },
  });
}

// --- Customers ---------------------------------------------------------------

export interface Customer {
  id: string;
  name: string;
  phone: string;
  note: string;
  is_archived: boolean;
  telegram_id: number | null;
  telegram_username: string;
  telegram_linked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CustomerBotLink {
  configured: boolean;
  username: string | null;
  url: string | null;
  linked_customers: number;
}

export type CustomerBotEventKind = "start" | "contact" | "receipt";
export type CustomerBotEventStatus = "received" | "linked" | "sent" | "failed";

export interface CustomerBotEvent {
  id: string;
  kind: CustomerBotEventKind;
  status: CustomerBotEventStatus;
  customer_id: string | null;
  customer_name: string | null;
  telegram_id: number | null;
  telegram_username: string;
  telegram_name: string;
  sale_id: string | null;
  sale_number: string;
  message_preview: string;
  error: string;
  created_at: string;
}

export function getCustomerBotLink(
  accessToken: string,
  signal?: AbortSignal,
): Promise<CustomerBotLink> {
  return apiRequest<CustomerBotLink>("/customer-bot/link", { accessToken, signal });
}

export function listCustomerBotEvents(
  accessToken: string,
  limit = 20,
  signal?: AbortSignal,
): Promise<CustomerBotEvent[]> {
  const query = queryString({ limit });
  return apiRequest<CustomerBotEvent[]>(`/customer-bot/events${query}`, {
    accessToken,
    signal,
  });
}

export interface CustomerPayload {
  name: string;
  phone: string;
  note?: string;
}

export interface CustomerUpdatePayload {
  name?: string;
  phone?: string;
  note?: string;
  is_archived?: boolean;
}

export interface CustomerBalance {
  customer_id: string;
  sales_count: number;
  total_sales: string;
  paid_amount: string;
  refunded_amount: string;
  outstanding: string;
}

export interface Debtor {
  customer_id: string;
  name: string;
  phone: string;
  sales_count: number;
  outstanding: string;
  is_archived: boolean;
}

export interface CustomerFilters {
  q?: string;
  include_archived?: boolean;
  limit?: number;
}

export function listCustomers(
  accessToken: string,
  filters: CustomerFilters = {},
  signal?: AbortSignal,
): Promise<{ items: Customer[]; page: PageInfo }> {
  const query = queryString({ ...filters, limit: filters.limit ?? 100 });
  return apiRequestPage<Customer>(`/customers${query}`, { accessToken, signal });
}

export function createCustomer(
  accessToken: string,
  payload: CustomerPayload,
): Promise<Customer> {
  return apiRequest<Customer>("/customers", {
    method: "POST",
    body: payload,
    accessToken,
  });
}

export function getCustomer(
  accessToken: string,
  customerId: string,
  signal?: AbortSignal,
): Promise<Customer> {
  return apiRequest<Customer>(`/customers/${customerId}`, { accessToken, signal });
}

export function updateCustomer(
  accessToken: string,
  customerId: string,
  payload: CustomerUpdatePayload,
): Promise<Customer> {
  return apiRequest<Customer>(`/customers/${customerId}`, {
    method: "PATCH",
    body: payload,
    accessToken,
  });
}

export function getCustomerBalance(
  accessToken: string,
  customerId: string,
  signal?: AbortSignal,
): Promise<CustomerBalance> {
  return apiRequest<CustomerBalance>(`/customers/${customerId}/balance`, {
    accessToken,
    signal,
  });
}

export function listDebtors(accessToken: string, signal?: AbortSignal): Promise<Debtor[]> {
  return apiRequest<Debtor[]>("/customers/debtors", { accessToken, signal });
}

export function listCustomerSales(
  accessToken: string,
  customerId: string,
  filters: { limit?: number } = {},
  signal?: AbortSignal,
): Promise<{ items: SaleSummary[]; page: PageInfo }> {
  const query = queryString({ limit: filters.limit ?? 100 });
  return apiRequestPage<SaleSummary>(`/customers/${customerId}/sales${query}`, {
    accessToken,
    signal,
  });
}

export function listCustomerPayments(
  accessToken: string,
  customerId: string,
  filters: { limit?: number } = {},
  signal?: AbortSignal,
): Promise<{ items: Payment[]; page: PageInfo }> {
  const query = queryString({ limit: filters.limit ?? 100 });
  return apiRequestPage<Payment>(`/customers/${customerId}/payments${query}`, {
    accessToken,
    signal,
  });
}

// --- Sales & payments --------------------------------------------------------

export type PricingMode = "retail" | "wholesale" | "tier" | "custom";
export type DiscountType = "none" | "amount" | "percent";
export type PaymentMethod = "cash" | "card";
export type SaleType = "retail" | "wholesale" | "mixed";
export type SaleStatus = "completed" | "returned_partially" | "returned";

export interface SaleDiscountInput {
  type: DiscountType;
  value: string;
}

export interface SaleItemInput {
  product_id: string;
  variant_id?: string | null;
  pack_template_id?: string | null;
  quantity: string;
  pricing_mode: PricingMode;
  custom_price?: string | null;
  discount?: SaleDiscountInput | null;
}

export interface SalePaymentInput {
  method: PaymentMethod;
  amount: string;
}

export interface SaleCreatePayload {
  operation_id: string;
  customer_id?: string | null;
  sale_type?: SaleType;
  note?: string;
  sale_discount?: SaleDiscountInput | null;
  items: SaleItemInput[];
  payments: SalePaymentInput[];
}

export interface SaleItem {
  id: string;
  product_id: string;
  variant?: ProductVariant | null;
  pack_template?: PackTemplate | null;
  product_name: string;
  unit_name: string;
  pack_size: number;
  composition_snapshot?: PackCompositionLine[];
  quantity: string;
  unit_price: string;
  unit_cost: string;
  pricing_mode: PricingMode;
  gross_amount: string;
  discount_type: DiscountType;
  discount_value: string;
  discount_amount: string;
  line_total: string;
  returned_quantity: string;
  created_at: string;
}

export interface Payment {
  id: string;
  sale_id: string;
  sale_number: string;
  customer_name: string | null;
  operation_id: string;
  amount: string;
  method: PaymentMethod;
  paid_at: string;
  reversal_of_id: string | null;
  is_reversal: boolean;
  reason: string;
  sale_outstanding: string;
  created_at: string;
}

export interface SaleSummary {
  id: string;
  number: string;
  customer_id: string | null;
  customer_name: string | null;
  sale_type: SaleType;
  status: SaleStatus;
  total_amount: string;
  paid_amount: string;
  refunded_amount: string;
  outstanding: string;
  created_at: string;
}

export interface CustomerSalesSummary {
  customer_id: string | null;
  customer_name: string | null;
  customer_phone: string | null;
  sales_count: number;
  total_amount: string;
  paid_amount: string;
  refunded_amount: string;
  outstanding: string;
  last_sale_at: string;
  last_sale_id: string | null;
}

export interface SaleDetail extends SaleSummary {
  customer_phone: string | null;
  created_by_name: string | null;
  subtotal: string;
  line_discount_amount: string;
  sale_discount_type: DiscountType;
  sale_discount_value: string;
  sale_discount_amount: string;
  note: string;
  items: SaleItem[];
  payments: Payment[];
  returns: unknown[];
}

export interface SaleDetailWithDedupe extends SaleDetail {
  dedupe: boolean;
}

export interface SaleFilters {
  from?: string;
  to?: string;
  customer_id?: string;
  status?: SaleStatus;
  q?: string;
  limit?: number;
  cursor?: string;
}

export interface PaymentFilters {
  method?: PaymentMethod;
  from?: string;
  to?: string;
  sale_id?: string;
  customer_id?: string;
  limit?: number;
  cursor?: string;
}

export interface ReceiptItem {
  product_name: string;
  variant_color?: string | null;
  pack_template_name?: string | null;
  unit_name: string;
  pack_size: number;
  composition?: PackCompositionLine[];
  quantity: string;
  unit_price: string;
  pricing_mode: PricingMode;
  discount_amount: string;
  line_total: string;
}

export interface ReceiptPayment {
  id: string;
  method: PaymentMethod;
  amount: string;
  paid_at: string;
  is_reversal: boolean;
  reversal_of_id: string | null;
}

export interface Receipt {
  shop: { name: string };
  number: string;
  status: SaleStatus;
  sale_type: SaleType;
  created_at: string;
  customer: { id: string; name: string; phone: string } | null;
  cashier: string | null;
  items: ReceiptItem[];
  subtotal: string;
  line_discount_amount: string;
  sale_discount_type: DiscountType;
  sale_discount_value: string;
  sale_discount_amount: string;
  total_amount: string;
  paid_amount: string;
  refunded_amount: string;
  outstanding: string;
  payments: ReceiptPayment[];
  note: string;
  footer: string;
}

export function createSale(
  accessToken: string,
  operationId: string,
  payload: SaleCreatePayload,
): Promise<SaleDetailWithDedupe> {
  return apiRequest<SaleDetailWithDedupe>("/sales", {
    method: "POST",
    body: payload,
    accessToken,
    headers: { "Idempotency-Key": operationId },
  });
}

export function listSales(
  accessToken: string,
  filters: SaleFilters = {},
  signal?: AbortSignal,
): Promise<{ items: SaleSummary[]; page: PageInfo }> {
  const query = queryString({ ...filters, limit: filters.limit ?? 100 });
  return apiRequestPage<SaleSummary>(`/sales${query}`, { accessToken, signal });
}

export function listSalesByCustomer(
  accessToken: string,
  filters: SaleFilters = {},
  signal?: AbortSignal,
): Promise<{ items: CustomerSalesSummary[]; page: PageInfo }> {
  const query = queryString({ ...filters, limit: filters.limit ?? 20 });
  return apiRequestPage<CustomerSalesSummary>(`/sales/by-customer${query}`, {
    accessToken,
    signal,
  });
}

export function getSale(
  accessToken: string,
  saleId: string,
  signal?: AbortSignal,
): Promise<SaleDetail> {
  return apiRequest<SaleDetail>(`/sales/${saleId}`, { accessToken, signal });
}

export function addSalePayment(
  accessToken: string,
  saleId: string,
  operationId: string,
  payload: { operation_id: string; method: PaymentMethod; amount: string },
): Promise<SaleDetailWithDedupe> {
  return apiRequest<SaleDetailWithDedupe>(`/sales/${saleId}/payments`, {
    method: "POST",
    body: payload,
    accessToken,
    headers: { "Idempotency-Key": operationId },
  });
}

export function getSaleReceipt(
  accessToken: string,
  saleId: string,
  signal?: AbortSignal,
): Promise<Receipt> {
  return apiRequest<Receipt>(`/sales/${saleId}/receipt`, { accessToken, signal });
}

export function listPayments(
  accessToken: string,
  filters: PaymentFilters = {},
  signal?: AbortSignal,
): Promise<{ items: Payment[]; page: PageInfo }> {
  const query = queryString({ ...filters, limit: filters.limit ?? 100 });
  return apiRequestPage<Payment>(`/payments${query}`, { accessToken, signal });
}

export function reversePayment(
  accessToken: string,
  paymentId: string,
  reason: string,
): Promise<Payment> {
  return apiRequest<Payment>(`/payments/${paymentId}/reverse`, {
    method: "POST",
    body: { reason },
    accessToken,
  });
}

// --- Accounting / analytics -------------------------------------------------

export interface AnalyticsFilters {
  from?: string;
  to?: string;
}

export interface AnalyticsMetrics {
  sales_count: number;
  customers_count: number;
  revenue_gross: string;
  refunds: string;
  revenue_net: string;
  cogs: string;
  gross_profit: string;
  cost_coverage_pct: string;
  cash_received: string;
  card_received: string;
  cash_in_total: string;
  supplier_paid_total: string;
  net_cashflow: string;
  receivables_current: string;
  payables_current: string;
  avg_sale_value: string;
  stock_value_cost: string;
  stock_value_retail: string;
  low_stock_count: number;
}

export interface AnalyticsDaily {
  date: string;
  sales_count: number;
  revenue: string;
}

export interface AnalyticsSummary {
  from: string | null;
  to: string | null;
  generated_at: string;
  metrics: AnalyticsMetrics;
  daily: AnalyticsDaily[];
}

export interface SupplierPayable {
  supplier_id: string;
  name: string;
  phone: string;
  purchases_count: number;
  total_purchases: string;
  paid_amount: string;
  outstanding: string;
}

export interface AnalyticsDebts {
  receivables_total: string;
  payables_total: string;
  receivables: Debtor[];
  payables: SupplierPayable[];
}

export interface AnalyticsTopProduct {
  product_id: string;
  product_name: string;
  quantity_sold: string;
  pairs_sold?: string;
  sales_count: number;
  revenue: string;
  cogs: string;
  gross_profit: string;
}

export interface AnalyticsSaleItem {
  product_name: string;
  variant_color?: string | null;
  pack_template_name?: string | null;
  composition_snapshot?: PackCompositionLine[];
  quantity: string;
  line_total: string;
}

export interface AnalyticsSale {
  id: string;
  number: string;
  created_at: string;
  customer_id: string | null;
  customer_name: string | null;
  status: SaleStatus;
  sale_type: SaleType;
  total_amount: string;
  paid_amount: string;
  refunded_amount: string;
  outstanding: string;
  cogs: string;
  gross_profit: string;
  items: AnalyticsSaleItem[];
}

export interface AnalyticsSaleFilters extends AnalyticsFilters {
  q?: string;
  status?: SaleStatus;
  limit?: number;
  cursor?: string;
}

export function getAnalyticsSummary(
  accessToken: string,
  filters: AnalyticsFilters = {},
  signal?: AbortSignal,
): Promise<AnalyticsSummary> {
  return apiRequest<AnalyticsSummary>(`/analytics/summary${queryString({ ...filters })}`, {
    accessToken,
    signal,
  });
}

export function getAnalyticsDebts(
  accessToken: string,
  signal?: AbortSignal,
): Promise<AnalyticsDebts> {
  return apiRequest<AnalyticsDebts>("/analytics/debts", { accessToken, signal });
}

export function listTopProducts(
  accessToken: string,
  filters: AnalyticsFilters & { sort?: "quantity" | "revenue"; limit?: number } = {},
  signal?: AbortSignal,
): Promise<AnalyticsTopProduct[]> {
  return apiRequest<AnalyticsTopProduct[]>(
    `/analytics/top-products${queryString({ ...filters })}`,
    { accessToken, signal },
  );
}

export function listAnalyticsSales(
  accessToken: string,
  filters: AnalyticsSaleFilters = {},
  signal?: AbortSignal,
): Promise<{ items: AnalyticsSale[]; page: PageInfo }> {
  const query = queryString({ ...filters, limit: filters.limit ?? 10 });
  return apiRequestPage<AnalyticsSale>(`/analytics/sales${query}`, {
    accessToken,
    signal,
  });
}

export async function downloadAnalyticsExcel(
  accessToken: string,
  filters: AnalyticsFilters = {},
): Promise<{ blob: Blob; filename: string }> {
  const response = await fetchWithRefresh(
    `${API_BASE}/analytics/export.xlsx${queryString({ ...filters })}`,
    accessToken,
    (token) => ({
      headers: {
        Accept: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    }),
    true,
  );
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    if (isErrorBody(body)) {
      throw new ApiError(
        body.error.code,
        body.error.message,
        response.status,
        body.error.request_id,
      );
    }
    throw new ApiError("http_error", "Server javobi noto'g'ri", response.status);
  }
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "savdoos-hisobot.xlsx";
  return { blob: await response.blob(), filename };
}
