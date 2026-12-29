import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { AppIcon } from "../components/AppIcon";
import { NumericInput } from "../components/NumericInput";
import { PurchaseHistoryCard } from "../features/purchases/PurchaseHistoryCard";
import {
  ApiError,
  createPurchase,
  listPackTemplates,
  listProductVariants,
  createSupplier,
  listProducts,
  listPurchases,
  listSuppliers,
  requireAccessToken,
  type Product,
  type PackTemplate,
  type ProductVariant,
  type PurchasePayload,
  type PurchasePaymentMethod,
} from "../lib/api";
import { formatQuantity } from "../lib/format";
import { paymentMethodLabel, t } from "../lib/i18n";
import { formatUzs } from "../lib/money";
import {
  formatCents,
  isWholePackQuantity,
  parseMoneyToCents,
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

const PAYMENT_METHODS: PurchasePaymentMethod[] = ["cash", "card", "transfer"];

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

interface DraftItem {
  productId: string;
  variantId: string;
  packTemplateId: string;
  quantity: string;
  unitCost: string;
}

function PurchaseVariantPicker({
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
        <label className={labelClass}>{t("posVariant")}</label>
        <select
          className={selectClass}
          value={variantId}
          onChange={(event) => onChange(event.target.value, "")}
          disabled={variantsQuery.isPending || variants.length === 0}
        >
          <option value="">{t("posLegacyPack")}</option>
          {variants.map((variant) => (
            <option key={variant.id} value={variant.id}>{variant.color}</option>
          ))}
        </select>
        {variantsQuery.isError ? <p className={errorBannerClass}>{errorText(variantsQuery.error)}</p> : null}
      </div>
      {variantId ? (
        <div>
          <label className={labelClass}>{t("posPackTemplate")}</label>
          <select
            className={selectClass}
            value={packTemplateId}
            onChange={(event) => onChange(variantId, event.target.value)}
            disabled={templatesQuery.isPending || templates.length === 0}
          >
            <option value="">{t("selectPlaceholder")}</option>
            {templates.map((template) => (
              <option key={template.id} value={template.id}>
                {template.name} · {template.composition.reduce((total, line) => total + line.pairs, 0)} {t("unitPiece")}
              </option>
            ))}
          </select>
          {templatesQuery.isError ? <p className={errorBannerClass}>{errorText(templatesQuery.error)}</p> : null}
        </div>
      ) : null}
    </div>
  );
}

function previewPurchaseTotalCents(items: DraftItem[]): bigint | null {
  let total = 0n;
  for (const item of items) {
    const quantity = item.quantity.trim();
    const unitCost = parseMoneyToCents(item.unitCost);
    if (!/^\d+$/.test(quantity) || unitCost === null) return null;
    total += BigInt(quantity) * unitCost;
  }
  return total;
}

function selectedProductOf(
  products: Product[],
  productId: string,
): Product | undefined {
  return products.find((product) => product.id === productId);
}

export function PurchasesPage() {
  const queryClient = useQueryClient();
  const [supplierId, setSupplierId] = useState("");
  const [note, setNote] = useState("");
  const [items, setItems] = useState<DraftItem[]>([
    { productId: "", variantId: "", packTemplateId: "", quantity: "1", unitCost: "" },
  ]);
  const [paidInFull, setPaidInFull] = useState(true);
  const [paidAmount, setPaidAmount] = useState("0");
  const [paymentMethod, setPaymentMethod] =
    useState<PurchasePaymentMethod>("cash");
  const [formError, setFormError] = useState<string | null>(null);
  const [supplierName, setSupplierName] = useState("");
  const [supplierPhone, setSupplierPhone] = useState("");

  const suppliersQuery = useQuery({
    queryKey: ["suppliers"],
    queryFn: () => listSuppliers(requireAccessToken()),
  });
  const productsQuery = useQuery({
    queryKey: ["products", "picker"],
    queryFn: () => listProducts(requireAccessToken(), { limit: 100 }),
  });
  const purchasesQuery = useQuery({
    queryKey: ["purchases"],
    queryFn: ({ signal }) => listPurchases(requireAccessToken(), signal),
  });

  const createPurchaseMutation = useMutation({
    mutationFn: (payload: PurchasePayload) =>
      createPurchase(requireAccessToken(), payload),
    onSuccess: () => {
      setItems([{ productId: "", variantId: "", packTemplateId: "", quantity: "1", unitCost: "" }]);
      setNote("");
      setPaidInFull(true);
      setPaidAmount("0");
      setPaymentMethod("cash");
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["purchases"] });
      void queryClient.invalidateQueries({ queryKey: ["products"] });
      void queryClient.invalidateQueries({ queryKey: ["stock"] });
      void queryClient.invalidateQueries({ queryKey: ["low-stock"] });
      void queryClient.invalidateQueries({ queryKey: ["movements"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });

  const createSupplierMutation = useMutation({
    mutationFn: () =>
      createSupplier(requireAccessToken(), {
        name: supplierName.trim(),
        phone: supplierPhone.trim(),
      }),
    onSuccess: () => {
      setSupplierName("");
      setSupplierPhone("");
      void queryClient.invalidateQueries({ queryKey: ["suppliers"] });
    },
  });

  const updateItem = (index: number, patch: Partial<DraftItem>) => {
    setItems((current) =>
      current.map((item, itemIndex) =>
        itemIndex === index ? { ...item, ...patch } : item,
      ),
    );
    setFormError(null);
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (items.length === 0) {
      setFormError(t("purchasesItemsEmpty"));
      return;
    }
    for (const item of items) {
      if (!item.productId || !item.unitCost.trim()) {
        setFormError(t("errorGeneric"));
        return;
      }
      if (!isWholePackQuantity(item.quantity)) {
        setFormError(t("purchasesErrQuantity"));
        return;
      }
      if (item.variantId && !item.packTemplateId) {
        setFormError(t("posChooseTemplate"));
        return;
      }
    }
    const totalCents = previewPurchaseTotalCents(items);
    if (totalCents === null) {
      setFormError(t("errorGeneric"));
      return;
    }
    let paidCents: bigint;
    if (paidInFull) {
      paidCents = totalCents;
    } else {
      const parsedPaid = parseMoneyToCents(paidAmount.trim() || "0");
      if (parsedPaid === null) {
        setFormError(t("errorGeneric"));
        return;
      }
      if (parsedPaid > totalCents) {
        setFormError(t("purchasesErrOverpay"));
        return;
      }
      if (parsedPaid < totalCents && !supplierId) {
        setFormError(t("purchasesErrSupplierRequired"));
        return;
      }
      paidCents = parsedPaid;
    }
    setFormError(null);
    createPurchaseMutation.mutate({
      supplier_id: supplierId || null,
      update_cost: false,
      note: note.trim(),
      paid_amount: formatCents(paidCents),
      payment_method: paymentMethod,
      items: items.map((item) => ({
        product_id: item.productId,
        ...(item.variantId
          ? {
              variant_id: item.variantId,
              pack_template_id: item.packTemplateId,
            }
          : {}),
        quantity: item.quantity.trim(),
        unit_cost: item.unitCost.trim(),
      })),
    });
  };

  const suppliers = suppliersQuery.data ?? [];
  const products = productsQuery.data?.items ?? [];
  const purchases = purchasesQuery.data ?? [];
  const totalCents = previewPurchaseTotalCents(items);
  const paidPreviewCents = parseMoneyToCents(paidAmount.trim() || "0");
  const debtPreviewCents =
    totalCents !== null &&
    paidPreviewCents !== null &&
    paidPreviewCents <= totalCents
      ? totalCents - paidPreviewCents
      : null;

  return (
    <div className="space-y-4">
      <h1 className={pageTitleClass}>{t("purchasesTitle")}</h1>

      <section className={`${cardClass} space-y-2`}>
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-400">
          {t("purchasesSuppliersTitle")}
        </h2>
        <div className="flex flex-wrap gap-1.5">
          {suppliers.length === 0 ? (
            <span className="text-xs text-slate-500 dark:text-slate-400">
              {t("commonEmpty")}
            </span>
          ) : (
            suppliers.map((supplier) => (
              <span key={supplier.id} className={pillClass}>
                {supplier.name}
                {supplier.phone ? ` · ${supplier.phone}` : ""}
              </span>
            ))
          )}
        </div>
        <div className="space-y-2">
          <input
            className={inputClass}
            value={supplierName}
            onChange={(event) => setSupplierName(event.target.value)}
            placeholder={t("purchasesSupplierNamePlaceholder")}
            aria-label={t("purchasesSupplierNamePlaceholder")}
          />
          <div className="flex gap-2">
            <input
              className={inputClass}
              value={supplierPhone}
              onChange={(event) => setSupplierPhone(event.target.value)}
              placeholder={t("purchasesSupplierPhonePlaceholder")}
              aria-label={t("purchasesSupplierPhonePlaceholder")}
              inputMode="tel"
            />
            <button
              type="button"
              className={`${secondaryButtonClass} shrink-0`}
              onClick={() => createSupplierMutation.mutate()}
              disabled={
                createSupplierMutation.isPending || !supplierName.trim()
              }
            >
              {t("purchasesAddSupplier")}
            </button>
          </div>
        </div>
        {createSupplierMutation.isError ? (
          <p className={errorBannerClass}>
            {errorText(createSupplierMutation.error)}
          </p>
        ) : null}
      </section>

      <form className={`${cardClass} space-y-3`} onSubmit={handleSubmit}>
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">
          {t("purchasesNew")}
        </h2>

        <div>
          <label className={labelClass} htmlFor="purchase-supplier">
            {t("purchasesSupplier")}
          </label>
          <select
            id="purchase-supplier"
            className={selectClass}
            value={supplierId}
            onChange={(event) => setSupplierId(event.target.value)}
          >
            <option value="">{t("purchasesSupplierNone")}</option>
            {suppliers.map((supplier) => (
              <option key={supplier.id} value={supplier.id}>
                {supplier.name}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-2">
          {items.map((item, index) => {
            const selectedProduct = selectedProductOf(products, item.productId);
            return (
              <div
                key={index}
                className="space-y-2 rounded-xl bg-slate-50 dark:bg-slate-900/60 p-3"
              >
                <div>
                  <label className={labelClass} htmlFor={`purchase-product-${index}`}>
                    {t("purchasesProduct")}
                  </label>
                  <select
                    id={`purchase-product-${index}`}
                    className={selectClass}
                    value={item.productId}
                    onChange={(event) => {
                      const productId = event.target.value;
                      const product = selectedProductOf(products, productId);
                      updateItem(index, {
                        productId,
                        variantId: "",
                        packTemplateId: "",
                        unitCost: product ? product.cost_price : "",
                      });
                    }}
                    required
                  >
                    <option value="">{t("selectPlaceholder")}</option>
                    {products.map((product) => (
                      <option key={product.id} value={product.id}>
                        {product.name} ({t("productsPackSize")}: {product.pack_size})
                      </option>
                    ))}
                  </select>
                  {selectedProduct ? (
                    <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 rounded-xl bg-emerald-50/80 px-3 py-2 text-xs text-emerald-900 dark:bg-emerald-500/10 dark:text-emerald-200">
                      <span>
                        {t("purchasesProductCost")}:{" "}
                        <strong className="font-semibold">
                          {formatUzs(selectedProduct.cost_price)}
                        </strong>
                      </span>
                      {!item.variantId ? (
                        <span>
                          {t("purchasesPackContains")}:{" "}
                          <strong className="font-semibold">
                            {formatQuantity(selectedProduct.pack_size)} {t("unitPiece")}
                          </strong>
                        </span>
                      ) : null}
                    </div>
                  ) : null}
                </div>
                {selectedProduct ? (
                  <PurchaseVariantPicker
                    productId={selectedProduct.id}
                    variantId={item.variantId}
                    packTemplateId={item.packTemplateId}
                    onChange={(variantId, packTemplateId) =>
                      updateItem(index, { variantId, packTemplateId })
                    }
                  />
                ) : null}
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className={labelClass} htmlFor={`purchase-qty-${index}`}>
                      {t("purchasesQuantity")} ({t("unitPack")})
                    </label>
                    <NumericInput
                      id={`purchase-qty-${index}`}
                      className={inputClass}
                      value={item.quantity}
                      onValueChange={(value) => updateItem(index, { quantity: value })}
                      required
                    />
                  </div>
                  <div>
                    <label className={labelClass} htmlFor={`purchase-cost-${index}`}>
                      {t("purchasesUnitCost")}
                    </label>
                    <NumericInput
                      id={`purchase-cost-${index}`}
                      className={inputClass}
                      value={item.unitCost}
                      onValueChange={(value) => updateItem(index, { unitCost: value })}
                      kind="decimal"
                      inputMode="decimal"
                      required
                    />
                  </div>
                </div>
                {items.length > 1 ? (
                  <button
                    type="button"
                    className={dangerButtonClass}
                    onClick={() =>
                      setItems((current) =>
                        current.filter((_, itemIndex) => itemIndex !== index),
                      )
                    }
                  >
                    {t("purchasesRemoveItem")}
                  </button>
                ) : null}
              </div>
            );
          })}
        </div>

        <button
          type="button"
          className={secondaryButtonClass}
          onClick={() =>
            setItems((current) => [
              ...current,
              { productId: "", variantId: "", packTemplateId: "", quantity: "1", unitCost: "" },
            ])
          }
        >
          {t("purchasesAddItem")}
        </button>

        <div className="space-y-3 rounded-xl border border-slate-200 p-3 dark:border-slate-800">
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm font-medium text-slate-800 dark:text-slate-200">
              {t("purchasesTotal")}
            </span>
            <span className="text-sm font-semibold text-slate-900 tabular-nums dark:text-slate-50">
              {totalCents === null ? "—" : formatUzs(formatCents(totalCents))}
            </span>
          </div>

          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={paidInFull}
              onChange={(event) => {
                setPaidInFull(event.target.checked);
                setFormError(null);
              }}
            />
            <span>
              <span className="block text-sm font-medium text-slate-800 dark:text-slate-200">
                {t("purchasesPaidInFull")}
              </span>
              <span className="block text-xs text-slate-500 dark:text-slate-400">
                {t("purchasesPaidInFullHint")}
              </span>
            </span>
          </label>

          {!paidInFull ? (
            <div>
              <label className={labelClass} htmlFor="purchase-paid-amount">
                {t("purchasesPaidAmount")}
              </label>
              <NumericInput
                id="purchase-paid-amount"
                className={inputClass}
                value={paidAmount}
                onValueChange={(value) => {
                  setPaidAmount(value);
                  setFormError(null);
                }}
                kind="decimal"
                inputMode="decimal"
                required
              />
              {totalCents !== null && paidPreviewCents !== null ? (
                paidPreviewCents > totalCents ? (
                  <p className="mt-1.5 text-xs text-red-600 dark:text-red-300">
                    {t("purchasesErrOverpay")}
                  </p>
                ) : debtPreviewCents !== null && debtPreviewCents > 0n ? (
                  <p className="mt-1.5 text-xs text-amber-800 dark:text-amber-200">
                    {t("purchasesOutstanding")}:{" "}
                    {formatUzs(formatCents(debtPreviewCents))}
                    {!supplierId ? ` · ${t("purchasesErrSupplierRequired")}` : ""}
                  </p>
                ) : null
              ) : null}
            </div>
          ) : null}

          <div>
            <label className={labelClass} htmlFor="purchase-payment-method">
              {t("posPaymentMethod")}
            </label>
            <select
              id="purchase-payment-method"
              className={selectClass}
              value={paymentMethod}
              onChange={(event) =>
                setPaymentMethod(event.target.value as PurchasePaymentMethod)
              }
            >
              {PAYMENT_METHODS.map((method) => (
                <option key={method} value={method}>
                  {paymentMethodLabel(method)}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className={labelClass} htmlFor="purchase-note">
            {t("purchasesNote")}
          </label>
          <input
            id="purchase-note"
            className={inputClass}
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
        </div>

        {formError || createPurchaseMutation.isError ? (
          <p className={errorBannerClass}>
            {formError ??
              (createPurchaseMutation.isError
                ? errorText(createPurchaseMutation.error)
                : t("errorGeneric"))}
          </p>
        ) : null}

        <button
          type="submit"
          className={primaryButtonClass}
          disabled={createPurchaseMutation.isPending || products.length === 0}
        >
          {createPurchaseMutation.isPending
            ? t("commonSaving")
            : t("purchasesSubmit")}
        </button>
      </form>

      <details id="purchase-history" className={`${cardClass} py-3`}>
        <summary className="tap-target flex cursor-pointer list-none select-none items-center justify-between gap-3 py-1 [&::-webkit-details-marker]:hidden">
          <span className="text-sm font-semibold text-slate-900 dark:text-slate-50">
            {t("purchasesListTitle")}
          </span>
          <span className="flex items-center gap-2">
            <span className={pillClass}>{purchases.length}</span>
            <AppIcon
              name="chevronDown"
              className="h-4 w-4 text-slate-400"
            />
          </span>
        </summary>
        <div className="mt-3 space-y-3">
          {purchasesQuery.isPending ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {t("commonLoading")}
            </p>
          ) : purchasesQuery.isError ? (
            <div className={`${errorBannerClass} space-y-2`}>
              <p>{errorText(purchasesQuery.error)}</p>
              <button
                type="button"
                className={secondaryButtonClass}
                onClick={() => void purchasesQuery.refetch()}
              >
                {t("retry")}
              </button>
            </div>
          ) : purchases.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-300 bg-white px-3 py-6 text-center text-xs text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400">
              {t("purchasesEmpty")}
            </p>
          ) : (
            purchases.map((purchase) => (
              <PurchaseHistoryCard key={purchase.id} purchase={purchase} />
            ))
          )}
        </div>
      </details>
    </div>
  );
}
