import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useDeferredValue, useMemo, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { NumericInput } from "../components/NumericInput";
import { ReceiptView } from "../features/pos/ReceiptView";
import {
  ApiError,
  createCustomer,
  createSale,
  getSaleReceipt,
  listPackTemplates,
  listProductVariants,
  listCategories,
  listCustomers,
  listProducts,
  listStock,
  requireAccessToken,
  type DiscountType,
  type PaymentMethod,
  type PackTemplate,
  type PricingMode,
  type Product,
  type ProductVariant,
  type SaleCreatePayload,
  type SaleDetailWithDedupe,
  type SaleType,
} from "../lib/api";
import { formatQuantity } from "../lib/format";
import { previewErrorLabel, t } from "../lib/i18n";
import { newOperationId } from "../lib/ids";
import { formatUzs } from "../lib/money";
import {
  formatCents,
  incrementQuantity,
  isQuantityOverStock,
  parseMoneyToCents,
  previewCart,
  type CartLineInput,
} from "../lib/sale-math";
import {
  cardClass,
  dangerButtonClass,
  errorBannerClass,
  inputClass,
  labelClass,
  pageTitleClass,
  pillClass,
  primaryButtonClass,
  secondaryButtonClass,
  selectClass,
} from "../lib/ui";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

interface CartLine {
  productId: string;
  product: Product;
  variantId: string;
  packTemplateId: string;
  quantity: string;
  pricingMode: PricingMode;
  customPrice: string;
  discountType: DiscountType;
  discountValue: string;
}

interface DraftPayment {
  method: PaymentMethod;
  amount: string;
}

interface SaleRequest {
  operationId: string;
  payload: SaleCreatePayload;
}

type CheckoutStep = 1 | 2 | 3;

const EMPTY_PAYMENT: DraftPayment = { method: "cash", amount: "" };

function CartVariantPicker({
  productId,
  variantId,
  packTemplateId,
  onChange,
}: {
  productId: string;
  variantId: string;
  packTemplateId: string;
  onChange: (variantId: string, packTemplateId: string) => void;
}) {
  const variantsQuery = useQuery({
    queryKey: ["product-variants", productId],
    queryFn: ({ signal }) => listProductVariants(requireAccessToken(), productId, signal),
  });
  const templatesQuery = useQuery({
    queryKey: ["pack-templates", variantId],
    queryFn: ({ signal }) => listPackTemplates(requireAccessToken(), variantId, signal),
    enabled: variantId !== "",
  });
  const variants: ProductVariant[] = variantsQuery.data ?? [];
  const templates: PackTemplate[] = templatesQuery.data ?? [];

  return (
    <div className="grid grid-cols-2 gap-2">
      <div>
        <label className={labelClass} htmlFor={`pos-variant-${productId}`}>
          {t("posVariant")}
        </label>
        <select
          id={`pos-variant-${productId}`}
          className={selectClass}
          value={variantId}
          onChange={(event) => onChange(event.target.value, "")}
          disabled={variantsQuery.isPending || variants.length === 0}
        >
          <option value="">{t("posLegacyPack")}</option>
          {variants.map((variant) => (
            <option key={variant.id} value={variant.id}>
              {variant.color}
            </option>
          ))}
        </select>
        {variantsQuery.isError ? (
          <p className="mt-1 text-xs text-red-600 dark:text-red-400">{errorText(variantsQuery.error)}</p>
        ) : null}
      </div>
      <div>
        <label className={labelClass} htmlFor={`pos-template-${productId}`}>
          {t("posPackTemplate")}
        </label>
        <select
          id={`pos-template-${productId}`}
          className={selectClass}
          value={packTemplateId}
          onChange={(event) => onChange(variantId, event.target.value)}
          disabled={!variantId || templatesQuery.isPending || templates.length === 0}
        >
          <option value="">{t("selectPlaceholder")}</option>
          {templates.map((template) => (
            <option key={template.id} value={template.id}>
              {template.name} · {template.composition.reduce((total, line) => total + line.pairs, 0)} {t("unitPiece")}
            </option>
          ))}
        </select>
        {templatesQuery.isError ? (
          <p className="mt-1 text-xs text-red-600 dark:text-red-400">{errorText(templatesQuery.error)}</p>
        ) : null}
      </div>
    </div>
  );
}

export function PosPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const query = deferredSearch.trim();
  const [categoryId, setCategoryId] = useState("");

  const [lines, setLines] = useState<CartLine[]>([]);
  const [customerId, setCustomerId] = useState("");
  const [showNewCustomer, setShowNewCustomer] = useState(false);
  const [newCustomerName, setNewCustomerName] = useState("");
  const [newCustomerPhone, setNewCustomerPhone] = useState("");
  const [customerError, setCustomerError] = useState<string | null>(null);
  const [payments, setPayments] = useState<DraftPayment[]>([EMPTY_PAYMENT]);
  const [autoAmount, setAutoAmount] = useState(true);
  const [note, setNote] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [step, setStep] = useState<CheckoutStep>(1);
  const [completedSale, setCompletedSale] = useState<SaleDetailWithDedupe | null>(null);
  const lastAttempt = useRef<{ snapshot: string; operationId: string } | null>(null);

  const categoriesQuery = useQuery({
    queryKey: ["categories", "pos"],
    queryFn: ({ signal }) => listCategories(requireAccessToken(), signal),
  });
  const productsQuery = useQuery({
    queryKey: ["products", "pos", categoryId, query],
    queryFn: ({ signal }) =>
      listProducts(
        requireAccessToken(),
        {
          q: query || undefined,
          category_id: categoryId,
          limit: 100,
        },
        signal,
      ),
    enabled: categoryId !== "",
  });
  const stockQuery = useQuery({
    queryKey: ["stock"],
    queryFn: ({ signal }) => listStock(requireAccessToken(), signal),
  });
  const stockByIdentity = useMemo(
    () =>
      new Map(
        (stockQuery.data ?? []).map((row) => [
          `${row.product.id}:${row.variant?.id ?? ""}:${row.pack_template?.id ?? ""}`,
          row.quantity,
        ]),
      ),
    [stockQuery.data],
  );
  const getLineStock = useCallback(
    (line: CartLine) =>
      stockByIdentity.get(
        `${line.productId}:${line.variantId}:${line.packTemplateId}`,
      ) ?? (line.variantId ? "0" : line.product.stock_quantity),
    [stockByIdentity],
  );
  const customersQuery = useQuery({
    queryKey: ["customers", "picker"],
    queryFn: ({ signal }) => listCustomers(requireAccessToken(), { limit: 100 }, signal),
  });

  const previewInputs = useMemo<CartLineInput[]>(
    () =>
      lines.map((line) => ({
        product: line.product,
        quantity: line.quantity,
        pricingMode: line.pricingMode,
        customPrice: line.customPrice,
        discountType: line.discountType,
        discountValue: line.discountValue,
        availableStock: getLineStock(line),
      })),
    [lines, getLineStock],
  );
  const preview = useMemo(() => previewCart(previewInputs, "none", ""), [previewInputs]);

  const autoTotal =
    autoAmount && payments.length === 1 && preview.totalCents !== null
      ? formatCents(preview.totalCents)
      : null;
  const effectivePayments = payments.map((payment, index) =>
    index === 0 && autoTotal !== null ? { ...payment, amount: autoTotal } : payment,
  );

  let paidCents: bigint | null = 0n;
  for (const payment of effectivePayments) {
    const raw = payment.amount.trim();
    if (!raw) continue;
    const cents = parseMoneyToCents(raw);
    if (cents === null || cents <= 0n) {
      paidCents = null;
      break;
    }
    paidCents += cents;
  }

  const debtCents =
    preview.totalCents !== null && paidCents !== null && preview.totalCents > paidCents
      ? preview.totalCents - paidCents
      : 0n;

  const createCustomerMutation = useMutation({
    mutationFn: () =>
      createCustomer(requireAccessToken(), {
        name: newCustomerName.trim(),
        phone: newCustomerPhone.trim(),
      }),
    onSuccess: (customer) => {
      setCustomerId(customer.id);
      setNewCustomerName("");
      setNewCustomerPhone("");
      setShowNewCustomer(false);
      setCustomerError(null);
      void queryClient.invalidateQueries({ queryKey: ["customers"] });
    },
    onError: (error) => setCustomerError(errorText(error)),
  });

  const createSaleMutation = useMutation({
    mutationFn: ({ operationId, payload }: SaleRequest) =>
      createSale(requireAccessToken(), operationId, payload),
    onSuccess: (sale) => {
      lastAttempt.current = null;
      setCompletedSale(sale);
      setLines([]);
      setCategoryId("");
      setSearch("");
      setCustomerId("");
      setShowNewCustomer(false);
      setNewCustomerName("");
      setNewCustomerPhone("");
      setCustomerError(null);
      setPayments([EMPTY_PAYMENT]);
      setAutoAmount(true);
      setNote("");
      setFormError(null);
      setStep(1);
      for (const key of [
        "products",
        "stock",
        "low-stock",
        "movements",
        "customers",
        "customer-balance",
        "debtors",
        "sales",
        "payments",
      ]) {
        void queryClient.invalidateQueries({ queryKey: [key] });
      }
    },
    onError: (error) => {
      setFormError(errorText(error));
      if (error instanceof ApiError && error.code === "insufficient_stock") {
        // Stock may have changed after the cart loaded. Refresh so the cart
        // immediately shows the new limit instead of letting the cashier retry blind.
        void queryClient.invalidateQueries({ queryKey: ["stock"] });
        void queryClient.invalidateQueries({ queryKey: ["products"] });
      }
    },
  });

  const completedSaleId = completedSale?.id ?? null;
  const receiptQuery = useQuery({
    queryKey: ["sale-receipt", completedSaleId],
    queryFn: ({ signal }) => {
      if (!completedSaleId) throw new Error("no completed sale");
      return getSaleReceipt(requireAccessToken(), completedSaleId, signal);
    },
    enabled: completedSaleId !== null,
  });

  const categories = categoriesQuery.data ?? [];
  const selectedCategoryName =
    categoryId === "none"
      ? t("productsCategoryNone")
      : (categories.find((category) => category.id === categoryId)?.name ?? "");
  const products = productsQuery.data?.items ?? [];
  const customers = customersQuery.data?.items ?? [];

  const chooseCategory = (nextCategoryId: string) => {
    setCategoryId(nextCategoryId);
    setSearch("");
    setFormError(null);
  };

  const addToCart = (product: Product) => {
    setFormError(null);
    const availableStock = product.stock_quantity;
    setLines((current) => {
      const existing = current.find((line) => line.productId === product.id);
      if (existing) {
        const nextQuantity = incrementQuantity(existing.quantity);
        if (isQuantityOverStock(nextQuantity, getLineStock(existing))) {
          return current;
        }
        return current.map((line) =>
          line.productId === product.id
            ? { ...line, quantity: nextQuantity }
            : line,
        );
      }
      if (isQuantityOverStock("1", availableStock)) {
        return current;
      }
      return [
        ...current,
        {
          productId: product.id,
          product,
          variantId: "",
          packTemplateId: "",
          quantity: "1",
          pricingMode: "retail",
          customPrice: "",
          discountType: "none",
          discountValue: "",
        },
      ];
    });
  };

  const updateLine = (
    productId: string,
    patch: Partial<Omit<CartLine, "productId" | "product">>,
  ) => {
    setFormError(null);
    setLines((current) =>
      current.map((line) => (line.productId === productId ? { ...line, ...patch } : line)),
    );
  };

  const removeLine = (productId: string) => {
    setFormError(null);
    setLines((current) => current.filter((line) => line.productId !== productId));
  };

  const updatePayment = (index: number, patch: Partial<DraftPayment>) => {
    setFormError(null);
    setPayments((current) =>
      current.map((payment, paymentIndex) =>
        paymentIndex === index ? { ...payment, ...patch } : payment,
      ),
    );
  };

  const removePayment = (index: number) => {
    setFormError(null);
    setAutoAmount(false);
    setPayments((current) => current.filter((_, paymentIndex) => paymentIndex !== index));
  };

  const addPaymentRow = () => {
    setFormError(null);
    setAutoAmount(false);
    setPayments((current) => {
      const nextMethod: PaymentMethod = current.some((row) => row.method === "cash")
        ? "card"
        : "cash";
      return [...current, { method: nextMethod, amount: "" }];
    });
  };

  const payInFull = () => {
    if (preview.totalCents === null) return;
    setFormError(null);
    setPayments((current) => [
      { method: current[0]?.method ?? "cash", amount: formatCents(preview.totalCents ?? 0n) },
    ]);
    setAutoAmount(true);
  };

  const submitNewCustomer = () => {
    setCustomerError(null);
    if (!newCustomerName.trim()) {
      setCustomerError(t("customersCreateErrorName"));
      return;
    }
    if (!newCustomerPhone.trim()) {
      setCustomerError(t("customersCreateErrorPhone"));
      return;
    }
    createCustomerMutation.mutate();
  };

  const parseSalePayments = () => {
    setFormError(null);
    if (lines.length === 0) {
      setFormError(t("posErrCartEmpty"));
      return null;
    }
    if (preview.error !== null || preview.totalCents === null) {
      setFormError(previewErrorLabel(preview.error));
      return null;
    }

    const parsedPayments: Array<{ method: PaymentMethod; amountCents: bigint }> = [];
    for (const payment of effectivePayments) {
      const raw = payment.amount.trim();
      if (!raw) continue;
      const cents = parseMoneyToCents(raw);
      if (cents === null || cents <= 0n) {
        setFormError(t("posErrPaymentInvalid"));
        return null;
      }
      parsedPayments.push({ method: payment.method, amountCents: cents });
    }
    const paidTotal = parsedPayments.reduce((sum, payment) => sum + payment.amountCents, 0n);
    if (paidTotal > preview.totalCents) {
      setFormError(t("posErrOverpay"));
      return null;
    }
    return { parsedPayments, paidTotal, totalCents: preview.totalCents };
  };

  const goToStep = (nextStep: CheckoutStep) => {
    setFormError(null);
    setStep(nextStep);
  };

  const goToPayment = () => {
    setFormError(null);
    if (lines.length === 0) return;
    if (lines.some((line) => line.variantId && !line.packTemplateId)) {
      setFormError(t("posChooseTemplate"));
      return;
    }
    if (preview.error !== null || preview.totalCents === null) {
      setFormError(previewErrorLabel(preview.error));
      return;
    }
    setStep(2);
  };

  const goToCustomer = () => {
    if (parseSalePayments() !== null) {
      setStep(3);
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (step !== 3) return;
    const parsed = parseSalePayments();
    if (parsed === null) return;
    const { parsedPayments, paidTotal, totalCents } = parsed;
    if (paidTotal < totalCents && !customerId) {
      setFormError(t("posErrCustomerRequired"));
      return;
    }

    const wholesaleLines = lines.filter(
      (line) => line.pricingMode === "wholesale" || line.pricingMode === "tier",
    ).length;
    const saleType: SaleType =
      wholesaleLines === 0 ? "retail" : wholesaleLines === lines.length ? "wholesale" : "mixed";

    const payload: SaleCreatePayload = {
      operation_id: "",
      customer_id: customerId || null,
      sale_type: saleType,
      note: note.trim() || undefined,
      items: lines.map((line) => ({
        product_id: line.productId,
        ...(line.variantId
          ? {
              variant_id: line.variantId,
              pack_template_id: line.packTemplateId,
            }
          : {}),
        quantity: line.quantity.trim(),
        pricing_mode: line.pricingMode,
        custom_price: line.pricingMode === "custom" ? line.customPrice.trim() : null,
        discount:
          line.discountType === "none"
            ? null
            : { type: line.discountType, value: line.discountValue.trim() },
      })),
      payments: parsedPayments.map((payment) => ({
        method: payment.method,
        amount: formatCents(payment.amountCents),
      })),
    };

    const snapshot = JSON.stringify({ ...payload, operation_id: undefined });
    if (lastAttempt.current?.snapshot !== snapshot) {
      lastAttempt.current = { snapshot, operationId: newOperationId() };
    }
    const operationId = lastAttempt.current.operationId;
    payload.operation_id = operationId;
    createSaleMutation.mutate({ operationId, payload });
  };

  const startNewSale = () => {
    lastAttempt.current = null;
    setCompletedSale(null);
    setPayments([EMPTY_PAYMENT]);
    setAutoAmount(true);
    setFormError(null);
    setStep(1);
    setCategoryId("");
    setSearch("");
  };

  if (completedSale) {
    return (
      <div className="space-y-4">
        <h1 className={pageTitleClass}>{t("posTitle")}</h1>
        <div className="rounded-2xl bg-emerald-50 dark:bg-emerald-500/10 px-4 py-3 text-sm font-semibold text-emerald-800 dark:text-emerald-200">
          {t("posSaleComplete")} · {completedSale.number} ·{" "}
          {formatUzs(completedSale.total_amount)}
        </div>
        {receiptQuery.isPending ? (
          <p className="py-6 text-center text-sm text-slate-500 dark:text-slate-400">{t("posReceiptLoading")}</p>
        ) : receiptQuery.isError ? (
          <div className={`${errorBannerClass} space-y-2`}>
            <p>{errorText(receiptQuery.error)}</p>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => void receiptQuery.refetch()}
            >
              {t("retry")}
            </button>
          </div>
        ) : receiptQuery.data ? (
          <ReceiptView receipt={receiptQuery.data} />
        ) : null}
        <div className="flex gap-2">
          <button type="button" className={`${primaryButtonClass} flex-1`} onClick={startNewSale}>
            {t("posNewSale")}
          </button>
          <Link
            to="/sales"
            className={`${secondaryButtonClass} tap-target flex items-center justify-center`}
          >
            {t("posSalesLink")}
          </Link>
        </div>
      </div>
    );
  }

  const totalReady = preview.totalCents !== null && preview.error === null;
  const lineDiscountCents = preview.lines.reduce(
    (sum, line) => sum + (line.discountAmountCents ?? 0n),
    0n,
  );

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h1 className={pageTitleClass}>{t("posTitle")}</h1>
        <div className="flex gap-1.5">
          <Link to="/sales" className={`${secondaryButtonClass} tap-target flex items-center`}>
            {t("posSalesLink")}
          </Link>
          <Link to="/customers" className={`${secondaryButtonClass} tap-target flex items-center`}>
            {t("posCustomersLink")}
          </Link>
        </div>
      </div>

      <ol className="grid grid-cols-3 gap-1.5" aria-label={t("posStepsLabel")}>
        {(
          [
            [1, t("posStepProducts")],
            [2, t("posStepPayment")],
            [3, t("posStepCustomer")],
          ] as const
        ).map(([number, label]) => (
          <li
            key={number}
            aria-current={step === number ? "step" : undefined}
            className={`rounded-xl border px-2 py-2 text-center ${
              step === number
                ? "border-slate-900 bg-slate-900 text-white dark:border-emerald-500 dark:bg-emerald-500 dark:text-slate-950"
                : number < step
                  ? "border-emerald-200 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/10 text-emerald-800 dark:text-emerald-200"
                  : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-500 dark:text-slate-400"
            }`}
          >
            <span className="block text-[10px] font-semibold uppercase tracking-wide">
              {number}
            </span>
            <span className="mt-0.5 block text-[11px] font-medium leading-tight">{label}</span>
          </li>
        ))}
      </ol>

      {step === 1 ? (
        <>
          <section className={`${cardClass} space-y-3`}>
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("posCategoryTitle")}</h2>
              {categoryId ? (
                <p className="mt-1 rounded-lg bg-slate-100 dark:bg-slate-800 px-2.5 py-1.5 text-sm font-semibold text-slate-900 dark:text-slate-50">
                  {t("posCategorySelected")}: {selectedCategoryName}
                </p>
              ) : (
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{t("posCategoryHint")}</p>
              )}
            </div>
            {categoriesQuery.isPending ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
            ) : categoriesQuery.isError ? (
              <div className={`${errorBannerClass} space-y-2`}>
                <p>{errorText(categoriesQuery.error)}</p>
                <button
                  type="button"
                  className={secondaryButtonClass}
                  onClick={() => void categoriesQuery.refetch()}
                >
                  {t("retry")}
                </button>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                {categories.map((category) => (
                  <button
                    key={category.id}
                    type="button"
                    aria-pressed={categoryId === category.id}
                    onClick={() => chooseCategory(category.id)}
                    className={`tap-target rounded-xl border px-3 py-2 text-xs font-medium transition ${
                      categoryId === category.id
                        ? "border-slate-900 bg-slate-900 text-white dark:border-emerald-500 dark:bg-emerald-500 dark:text-slate-950"
                        : "border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/60"
                    }`}
                  >
                    {category.name}
                  </button>
                ))}
                <button
                  type="button"
                  aria-pressed={categoryId === "none"}
                  onClick={() => chooseCategory("none")}
                  className={`tap-target rounded-xl border px-3 py-2 text-xs font-medium transition ${
                    categoryId === "none"
                      ? "border-slate-900 bg-slate-900 text-white dark:border-emerald-500 dark:bg-emerald-500 dark:text-slate-950"
                      : "border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/60"
                  }`}
                >
                  {t("productsCategoryNone")}
                </button>
              </div>
            )}
          </section>

          {categoryId !== "" ? (
            <>
              <input
                type="search"
                className={inputClass}
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder={t("posSearchPlaceholder")}
                aria-label={t("posSearchPlaceholder")}
              />

              {productsQuery.isPending ? (
                <p className="py-6 text-center text-sm text-slate-500 dark:text-slate-400">
                  {t("commonLoading")}
                </p>
              ) : productsQuery.isError ? (
                <div className={`${errorBannerClass} space-y-2`}>
                  <p>{errorText(productsQuery.error)}</p>
                  <button
                    type="button"
                    className={secondaryButtonClass}
                    onClick={() => void productsQuery.refetch()}
                  >
                    {t("retry")}
                  </button>
                </div>
              ) : products.length === 0 ? (
                <section className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 p-8 text-center">
                  <p className="text-sm font-medium text-slate-900 dark:text-slate-50">
                    {query ? t("posNoResults") : t("posCategoryEmpty")}
                  </p>
                  {query ? null : (
                    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{t("posEmptyBody")}</p>
                  )}
                  {query ? null : (
                    <Link
                      to="/products"
                      className="tap-target mt-4 inline-flex items-center justify-center rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white dark:bg-emerald-500 dark:text-slate-950"
                    >
                      {t("productsAdd")}
                    </Link>
                  )}
                </section>
              ) : (
                <div className="grid grid-cols-2 gap-2">
                  {products.map((product) => {
                    const stockRaw = product.stock_quantity;
                    const stockNumber = Number(stockRaw);
                    const outOfStock = Number.isFinite(stockNumber) && stockNumber <= 0;
                    const cartLine = lines.find((line) => line.productId === product.id);
                    const inCart = cartLine !== undefined;
                    const atStockLimit =
                      cartLine !== undefined &&
                      isQuantityOverStock(
                        incrementQuantity(cartLine.quantity),
                        getLineStock(cartLine),
                      );
                    return (
                      <button
                        key={product.id}
                        type="button"
                        onClick={() => addToCart(product)}
                        disabled={outOfStock || atStockLimit}
                        aria-label={product.name}
                        className={`${cardClass} space-y-1.5 text-left transition disabled:opacity-60`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <h2 className="min-w-0 truncate text-sm font-semibold text-slate-900 dark:text-slate-50">
                            {product.name}
                          </h2>
                          {product.image ? (
                            <img
                              src={product.image}
                              alt={product.name}
                              className="h-10 w-10 shrink-0 rounded-lg border border-slate-200 dark:border-slate-800 object-cover"
                            />
                          ) : null}
                        </div>
                        <p className="text-sm font-semibold text-slate-900 dark:text-slate-50">
                          {formatUzs(product.retail_price)}
                        </p>
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          {t("posStockLabel")}:{" "}
                          {formatQuantity(stockRaw)} {t("unitPack")}
                        </p>
                        {outOfStock ? (
                          <span className="inline-flex items-center rounded-full bg-red-50 dark:bg-red-500/10 px-2 py-0.5 text-[11px] font-medium text-red-700 dark:text-red-300">
                            {t("posOutOfStock")}
                          </span>
                        ) : atStockLimit ? (
                          <span className={pillClass}>{t("posStockLimitReached")}</span>
                        ) : inCart ? (
                          <span className={pillClass}>{t("posCartTitle")}</span>
                        ) : null}
                      </button>
                    );
                  })}
                </div>
              )}
            </>
          ) : null}
        </>
      ) : null}

      <form className="space-y-4" onSubmit={handleSubmit}>
        {step === 1 ? (
          <>
        <section className={`${cardClass} space-y-3`}>
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">
              {t("posCartTitle")}
              {lines.length > 0 ? ` (${lines.length})` : ""}
            </h2>
            {lines.length > 0 ? (
              <button
                type="button"
                className={secondaryButtonClass}
                onClick={() => {
                  setLines([]);
                  setFormError(null);
                }}
              >
                {t("posClearCart")}
              </button>
            ) : null}
          </div>

          {lines.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 px-3 py-4 text-center text-xs text-slate-500 dark:text-slate-400">
              {t("posCartEmpty")}
            </p>
          ) : (
            <div className="space-y-2">
              {lines.map((line, index) => {
                const linePreview = preview.lines[index];
                const lineError = linePreview?.error ?? null;
                const unitPriceCents = linePreview?.unitPriceCents ?? null;
                const lineTotalCents = linePreview?.lineTotalCents ?? null;
                const stockRaw = getLineStock(line);
                return (
                  <div key={line.productId} className="space-y-2 rounded-xl bg-slate-50 dark:bg-slate-900/60 p-3">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-50">
                          {line.product.name}
                        </p>
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          {t("posStockLabel")}: {formatQuantity(stockRaw)}{" "}
                          {t("unitPack")}
                        </p>
                      </div>
                      <button
                        type="button"
                        className={dangerButtonClass}
                        aria-label={`${t("posRemoveLine")} ${line.product.name}`}
                        onClick={() => removeLine(line.productId)}
                      >
                        {t("posRemoveLine")}
                      </button>
                    </div>

                    <CartVariantPicker
                      productId={line.productId}
                      variantId={line.variantId}
                      packTemplateId={line.packTemplateId}
                      onChange={(variantId, packTemplateId) =>
                        updateLine(line.productId, { variantId, packTemplateId })
                      }
                    />

                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className={labelClass} htmlFor={`pos-qty-${line.productId}`}>
                          {t("posQuantity")}
                        </label>
                        <NumericInput
                          id={`pos-qty-${line.productId}`}
                          className={inputClass}
                          value={line.quantity}
                          aria-invalid={
                            lineError === "invalid_quantity" ||
                            lineError === "insufficient_stock"
                              ? true
                              : undefined
                          }
                          aria-describedby={
                            lineError === "insufficient_stock"
                              ? `pos-qty-stock-${line.productId}`
                              : undefined
                          }
                          onValueChange={(value) =>
                            updateLine(line.productId, { quantity: value })
                          }
                        />
                        {lineError === "insufficient_stock" ? (
                          <p
                            id={`pos-qty-stock-${line.productId}`}
                            className="mt-1 text-xs font-medium text-red-600 dark:text-red-400"
                          >
                            {previewErrorLabel(lineError)}
                          </p>
                        ) : null}
                      </div>
                      <div>
                        <label className={labelClass} htmlFor={`pos-discount-${line.productId}`}>
                          {t("posLineDiscount")}
                        </label>
                        <select
                          id={`pos-discount-${line.productId}`}
                          className={selectClass}
                          value={line.discountType}
                          onChange={(event) =>
                            updateLine(line.productId, {
                              discountType: event.target.value as DiscountType,
                            })
                          }
                        >
                          <option value="none">{t("posDiscountNone")}</option>
                          <option value="amount">{t("posDiscountAmount")}</option>
                          <option value="percent">{t("posDiscountPercent")}</option>
                        </select>
                      </div>
                    </div>

                    {line.discountType !== "none" ? (
                      <div>
                        <label
                          className={labelClass}
                          htmlFor={`pos-discount-value-${line.productId}`}
                        >
                          {t("posDiscountValue")}
                        </label>
                        <NumericInput
                          id={`pos-discount-value-${line.productId}`}
                          className={inputClass}
                          value={line.discountValue}
                          onValueChange={(value) =>
                            updateLine(line.productId, { discountValue: value })
                          }
                          kind="decimal"
                          inputMode="decimal"
                        />
                      </div>
                    ) : null}

                    <div className="flex items-baseline justify-between gap-2 text-xs">
                      {lineError && lineError !== "insufficient_stock" ? (
                        <span className="text-red-600 dark:text-red-400">{previewErrorLabel(lineError)}</span>
                      ) : (
                        <span className="text-slate-500 dark:text-slate-400">
                          {unitPriceCents !== null
                            ? `${formatUzs(formatCents(unitPriceCents))} × ${formatQuantity(line.quantity)} ${t("unitPack")}`
                            : ""}
                        </span>
                      )}
                      {lineTotalCents !== null ? (
                        <span className="font-semibold text-slate-900 dark:text-slate-50">
                          {formatUzs(formatCents(lineTotalCents))}
                        </span>
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

            {formError ? <p className={errorBannerClass}>{formError}</p> : null}
            <button
              type="button"
              className={primaryButtonClass}
              onClick={goToPayment}
              disabled={lines.length === 0}
            >
              {t("posNext")}
            </button>
          </>
        ) : null}

        {step === 3 ? (
          <>
        <section className={`${cardClass} space-y-3`}>
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">
              {t("posCustomerOptional")}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-slate-400">{t("posCustomerHint")}</p>
          </div>
          <div>
            <label className={labelClass} htmlFor="pos-customer">
              {t("posCustomer")}
            </label>
            <select
              id="pos-customer"
              className={selectClass}
              value={customerId}
              onChange={(event) => {
                setCustomerId(event.target.value);
                setFormError(null);
              }}
            >
              <option value="">{t("posCustomerNone")}</option>
              {customers.map((customer) => (
                <option key={customer.id} value={customer.id}>
                  {customer.name} · {customer.phone}
                </option>
              ))}
            </select>
          </div>

          {showNewCustomer ? (
            <div className="space-y-2 rounded-xl bg-slate-50 dark:bg-slate-900/60 p-3">
              <div>
                <label className={labelClass} htmlFor="pos-new-customer-name">
                  {t("posNewCustomerName")}
                </label>
                <input
                  id="pos-new-customer-name"
                  className={inputClass}
                  value={newCustomerName}
                  onChange={(event) => setNewCustomerName(event.target.value)}
                />
              </div>
              <div>
                <label className={labelClass} htmlFor="pos-new-customer-phone">
                  {t("posNewCustomerPhone")}
                </label>
                <input
                  id="pos-new-customer-phone"
                  className={inputClass}
                  value={newCustomerPhone}
                  onChange={(event) => setNewCustomerPhone(event.target.value)}
                  inputMode="tel"
                />
              </div>
              {customerError ? <p className={errorBannerClass}>{customerError}</p> : null}
              <div className="flex gap-2">
                <button
                  type="button"
                  className={`${primaryButtonClass} flex-1`}
                  onClick={submitNewCustomer}
                  disabled={
                    createCustomerMutation.isPending ||
                    !newCustomerName.trim() ||
                    !newCustomerPhone.trim()
                  }
                >
                  {createCustomerMutation.isPending
                    ? t("commonSaving")
                    : t("posAddCustomer")}
                </button>
                <button
                  type="button"
                  className={secondaryButtonClass}
                  onClick={() => {
                    setShowNewCustomer(false);
                    setCustomerError(null);
                  }}
                >
                  {t("commonCancel")}
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => setShowNewCustomer(true)}
            >
              {t("posNewCustomer")}
            </button>
          )}
        </section>
          </>
        ) : null}

        {step === 2 ? (
          <>
        <section className={`${cardClass} space-y-3`}>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("posDiscountSummary")}</h2>
          <ul className="space-y-2">
            {lines.map((line, index) => {
              const discountCents = preview.lines[index]?.discountAmountCents ?? 0n;
              return (
                <li
                  key={line.productId}
                  className="flex items-center justify-between gap-2 text-xs"
                >
                  <span className="min-w-0 text-slate-700 dark:text-slate-200">
                    {line.product.name} · {formatQuantity(line.quantity)} {t("unitPack")}
                  </span>
                  {discountCents > 0n ? (
                    <span className="shrink-0 font-medium text-amber-800 dark:text-amber-200">
                      −{formatUzs(formatCents(discountCents))}
                    </span>
                  ) : (
                    <span className="shrink-0 text-slate-500 dark:text-slate-400">{t("posNoDiscount")}</span>
                  )}
                </li>
              );
            })}
          </ul>
          <div>
            <label className={labelClass} htmlFor="pos-note">
              {t("posNote")}
            </label>
            <input
              id="pos-note"
              className={inputClass}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </div>
        </section>

        <section className={`${cardClass} space-y-3`}>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("posPayments")}</h2>
          {payments.map((payment, index) => (
            <div key={index} className="grid grid-cols-[1fr_1fr_auto] items-end gap-2">
              <div>
                <label className={labelClass} htmlFor={`pos-payment-method-${index}`}>
                  {t("posPaymentMethod")}
                </label>
                <select
                  id={`pos-payment-method-${index}`}
                  className={selectClass}
                  value={payment.method}
                  onChange={(event) =>
                    updatePayment(index, { method: event.target.value as PaymentMethod })
                  }
                >
                  <option value="cash">{t("paymentCash")}</option>
                  <option value="card">{t("paymentCard")}</option>
                </select>
              </div>
              <div>
                <label className={labelClass} htmlFor={`pos-payment-amount-${index}`}>
                  {t("posPaymentAmount")}
                </label>
                <NumericInput
                  id={`pos-payment-amount-${index}`}
                  className={inputClass}
                  value={index === 0 && autoTotal !== null ? autoTotal : payment.amount}
                  onValueChange={(value) => {
                    setAutoAmount(false);
                    updatePayment(index, { amount: value });
                  }}
                  kind="decimal"
                  inputMode="decimal"
                />
              </div>
              <button
                type="button"
                className={dangerButtonClass}
                aria-label={`${t("posRemovePayment")} ${index + 1}`}
                onClick={() => removePayment(index)}
              >
                ×
              </button>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={payInFull}
              disabled={!totalReady}
            >
              {t("posPayFull")}
            </button>
            <button type="button" className={secondaryButtonClass} onClick={addPaymentRow}>
              {t("posAddPayment")}
            </button>
          </div>
        </section>
          </>
        ) : null}

        {step !== 1 ? (
        <section className={`${cardClass} space-y-2`}>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("posSummary")}</h2>
          {preview.error !== null ? (
            <p className={errorBannerClass}>{previewErrorLabel(preview.error)}</p>
          ) : null}
          <div className="space-y-1 text-sm">
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-slate-600 dark:text-slate-300">{t("posTotal")}</span>
              <span className="font-semibold text-slate-900 dark:text-slate-50">
                {preview.totalCents !== null
                  ? formatUzs(formatCents(preview.totalCents))
                  : "—"}
              </span>
            </div>
            {lineDiscountCents > 0n ? (
              <div className="flex items-baseline justify-between gap-2 text-xs">
                <span className="text-slate-600 dark:text-slate-300">{t("posDiscountTotal")}</span>
                <span className="font-medium text-amber-800 dark:text-amber-200">
                  −{formatUzs(formatCents(lineDiscountCents))}
                </span>
              </div>
            ) : null}
            <div className="flex items-baseline justify-between gap-2 text-xs">
              <span className="text-slate-600 dark:text-slate-300">{t("posPaid")}</span>
              <span className="text-slate-800 dark:text-slate-200">
                {paidCents !== null ? formatUzs(formatCents(paidCents)) : "—"}
              </span>
            </div>
            <div className="flex items-baseline justify-between gap-2 text-xs">
              <span className="text-slate-600 dark:text-slate-300">{t("posDebt")}</span>
              <span className="font-medium text-amber-800 dark:text-amber-200">
                {preview.totalCents !== null && paidCents !== null
                  ? formatUzs(formatCents(debtCents))
                  : "—"}
              </span>
            </div>
          </div>
          {step === 3 && debtCents > 0n && !customerId ? (
            <p className="rounded-xl bg-amber-50 dark:bg-amber-500/10 px-3 py-2 text-xs text-amber-800 dark:text-amber-200">
              {t("posErrCustomerRequired")}
            </p>
          ) : null}
          {formError ? <p className={errorBannerClass}>{formError}</p> : null}
          {step === 2 ? (
            <div key="payment-actions" className="flex gap-2">
              <button
                type="button"
                className={secondaryButtonClass}
                onClick={() => goToStep(1)}
              >
                {t("posBack")}
              </button>
              <button
                type="button"
                className={`${primaryButtonClass} flex-1`}
                onClick={goToCustomer}
              >
                {t("posNext")}
              </button>
            </div>
          ) : (
            <div key="customer-actions" className="flex gap-2">
              <button
                type="button"
                className={secondaryButtonClass}
                onClick={() => goToStep(2)}
                disabled={createSaleMutation.isPending}
              >
                {t("posBack")}
              </button>
              <button
                type="submit"
                className={`${primaryButtonClass} flex-1`}
                disabled={createSaleMutation.isPending || lines.length === 0}
              >
                {createSaleMutation.isPending ? t("posSubmitting") : t("posSubmit")}
              </button>
            </div>
          )}
        </section>
        ) : null}
      </form>
    </div>
  );
}
