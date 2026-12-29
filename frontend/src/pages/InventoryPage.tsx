import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { NumericInput } from "../components/NumericInput";
import {
  ADJUSTMENT_REASONS,
  ApiError,
  createAdjustment,
  listLowStock,
  listPackTemplates,
  listProductVariants,
  listProducts,
  listStock,
  listStockMovements,
  requireAccessToken,
  type MovementType,
  type PackTemplate,
  type ProductVariant,
} from "../lib/api";
import { movementLabel, reasonLabel, t } from "../lib/i18n";
import { isWholePackDelta } from "../lib/sale-math";
import {
  cardClass,
  errorBannerClass,
  inputClass,
  labelClass,
  pageTitleClass,
  pillClass,
  primaryButtonClass,
  secondaryButtonClass,
  selectClass,
  successPillClass,
  warnPillClass,
} from "../lib/ui";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

function formatDateTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("uz-UZ", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatQuantity(value: string): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return value;
  return number.toLocaleString("uz-UZ", { maximumFractionDigits: 3 });
}

function signedQuantity(value: string): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return value;
  const prefix = number > 0 ? "+" : "";
  return `${prefix}${formatQuantity(value)}`;
}

const MOVEMENTS_PAGE_SIZE = 10;

export function InventoryPage() {
  const queryClient = useQueryClient();
  const [productId, setProductId] = useState("");
  const [variantId, setVariantId] = useState("");
  const [packTemplateId, setPackTemplateId] = useState("");
  const [delta, setDelta] = useState("");
  const [reason, setReason] = useState<string>("damage");
  const [note, setNote] = useState("");
  const [movementType, setMovementType] = useState<string>("");
  const [movementCursors, setMovementCursors] = useState<Array<string | null>>([null]);
  const [movementPageIndex, setMovementPageIndex] = useState(0);
  const [formError, setFormError] = useState<string | null>(null);
  const movementCursor = movementCursors[movementPageIndex] ?? null;

  const productsQuery = useQuery({
    queryKey: ["products", "picker"],
    queryFn: () => listProducts(requireAccessToken(), { limit: 100 }),
  });
  const variantsQuery = useQuery({
    queryKey: ["product-variants", productId],
    queryFn: ({ signal }) => listProductVariants(requireAccessToken(), productId, signal),
    enabled: productId !== "",
  });
  const templatesQuery = useQuery({
    queryKey: ["pack-templates", variantId],
    queryFn: ({ signal }) => listPackTemplates(requireAccessToken(), variantId, signal),
    enabled: variantId !== "",
  });
  const stockQuery = useQuery({
    queryKey: ["stock"],
    queryFn: ({ signal }) => listStock(requireAccessToken(), signal),
  });
  const lowStockQuery = useQuery({
    queryKey: ["low-stock"],
    queryFn: ({ signal }) => listLowStock(requireAccessToken(), signal),
  });
  const movementsQuery = useQuery({
    queryKey: ["movements", movementType, movementCursor],
    queryFn: ({ signal }) =>
      listStockMovements(
        requireAccessToken(),
        {
          type: movementType || undefined,
          cursor: movementCursor ?? undefined,
          limit: MOVEMENTS_PAGE_SIZE,
        },
        signal,
      ),
  });

  const adjustmentMutation = useMutation({
    mutationFn: () =>
      createAdjustment(requireAccessToken(), {
        product_id: productId,
        ...(variantId
          ? {
              variant_id: variantId,
              pack_template_id: packTemplateId,
            }
          : {}),
        quantity_delta: delta.trim(),
        reason_code: reason,
        note: note.trim(),
      }),
    onSuccess: () => {
      setDelta("");
      setNote("");
      setVariantId("");
      setPackTemplateId("");
      setFormError(null);
      setMovementCursors([null]);
      setMovementPageIndex(0);
      void queryClient.invalidateQueries({ queryKey: ["stock"] });
      void queryClient.invalidateQueries({ queryKey: ["low-stock"] });
      void queryClient.invalidateQueries({ queryKey: ["movements"] });
      void queryClient.invalidateQueries({ queryKey: ["products"] });
    },
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    if (!productId) return;
    if (variantId && !packTemplateId) {
      setFormError(t("posChooseTemplate"));
      return;
    }
    if (!isWholePackDelta(delta)) {
      setFormError(t("inventoryErrQuantity"));
      return;
    }
    adjustmentMutation.mutate();
  };

  const products = productsQuery.data?.items ?? [];
  const variants: ProductVariant[] = variantsQuery.data ?? [];
  const templates: PackTemplate[] = templatesQuery.data ?? [];
  const stock = stockQuery.data ?? [];
  const lowStock = lowStockQuery.data ?? [];
  const movements = movementsQuery.data?.items ?? [];
  const movementPageInfo = movementsQuery.data?.page ?? {
    next_cursor: null,
    has_more: false,
  };
  const hasNextMovementPage =
    movementPageInfo.has_more && movementPageInfo.next_cursor !== null;

  const goToNextMovementPage = () => {
    if (!hasNextMovementPage || movementPageInfo.next_cursor === null) return;
    const nextCursor = movementPageInfo.next_cursor;
    setMovementCursors((current) => {
      const next = current.slice(0, movementPageIndex + 1);
      next[movementPageIndex + 1] = nextCursor;
      return next;
    });
    setMovementPageIndex(movementPageIndex + 1);
  };

  const goToPreviousMovementPage = () => {
    if (movementPageIndex === 0) return;
    setMovementPageIndex(movementPageIndex - 1);
  };

  return (
    <div className="space-y-4">
      <h1 className={pageTitleClass}>{t("inventoryTitle")}</h1>

      <section className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("inventoryLowTitle")}</h2>
          <span className={lowStock.length > 0 ? warnPillClass : successPillClass}>
            {lowStock.length}
          </span>
        </div>
        {lowStockQuery.isPending ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
        ) : lowStock.length === 0 ? (
          <p className="rounded-xl bg-emerald-50 dark:bg-emerald-500/10 px-3 py-2 text-xs text-emerald-800 dark:text-emerald-200">
            {t("inventoryLowEmpty")}
          </p>
        ) : (
          <div className="space-y-2">
            {lowStock.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-amber-200 dark:border-amber-500/30 bg-amber-50 dark:bg-amber-500/10 px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-50">{item.name}</p>
                  <p className="text-xs text-slate-600 dark:text-slate-300">
                    {t("inventoryMinStockLabel")}: {formatQuantity(item.min_stock)}{" "}
                    {t("unitPack")}
                  </p>
                </div>
                <div className="text-right">
                  <span className={warnPillClass}>{t("inventoryLowBadge")}</span>
                  <p className="mt-1 text-xs font-semibold text-amber-900 dark:text-amber-100">
                    {formatQuantity(item.stock_quantity)} {t("unitPack")}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("inventoryStockTitle")}</h2>
        {stockQuery.isPending ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
        ) : stockQuery.isError ? (
          <div className={`${errorBannerClass} space-y-2`}>
            <p>{errorText(stockQuery.error)}</p>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => void stockQuery.refetch()}
            >
              {t("retry")}
            </button>
          </div>
        ) : stock.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-6 text-center text-xs text-slate-500 dark:text-slate-400">
            {t("inventoryStockEmpty")}
          </p>
        ) : (
          <div className="space-y-2">
            {stock.map((row) => (
              <div
                key={row.id}
                className={`${cardClass} flex items-center justify-between gap-3 py-3`}
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-50">
                    {row.product.name}
                    {row.variant?.color ? ` · ${row.variant.color}` : ""}
                    {row.pack_template?.name ? ` · ${row.pack_template.name}` : ""}
                  </p>
                  {row.pack_template?.composition.length ? (
                    <p className="text-[10px] text-slate-500 dark:text-slate-400">
                      {row.pack_template.composition
                        .map((line) => `${line.size}: ${line.pairs}`)
                        .join(" · ")}
                    </p>
                  ) : null}
                  <p className="text-xs text-slate-500 dark:text-slate-400">{row.location_name}</p>
                </div>
                <span
                  className={`shrink-0 text-sm font-semibold ${
                    Number(row.quantity) > 0 ? "text-slate-900 dark:text-slate-50" : "text-slate-400 dark:text-slate-400"
                  }`}
                >
                  {formatQuantity(row.quantity)} {t("unitPack")}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>

      <form className={`${cardClass} space-y-3`} onSubmit={handleSubmit}>
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("inventoryAdjustTitle")}</h2>
        <div>
          <label className={labelClass} htmlFor="adjust-product">
            {t("inventoryProduct")}
          </label>
          <select
            id="adjust-product"
            className={selectClass}
            value={productId}
            onChange={(event) => {
              setProductId(event.target.value);
              setVariantId("");
              setPackTemplateId("");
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
        </div>

        {productId && variantsQuery.isPending ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
        ) : productId && variantsQuery.isError ? (
          <p className={errorBannerClass}>{errorText(variantsQuery.error)}</p>
        ) : productId && variants.length > 0 ? (
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className={labelClass} htmlFor="adjust-variant">
                {t("posVariant")}
              </label>
              <select
                id="adjust-variant"
                className={selectClass}
                value={variantId}
                onChange={(event) => {
                  setVariantId(event.target.value);
                  setPackTemplateId("");
                }}
              >
                <option value="">{t("posLegacyPack")}</option>
                {variants.map((variant) => (
                  <option key={variant.id} value={variant.id}>{variant.color}</option>
                ))}
              </select>
            </div>
            {variantId ? (
              <div>
                <label className={labelClass} htmlFor="adjust-pack-template">
                  {t("posPackTemplate")}
                </label>
                <select
                  id="adjust-pack-template"
                  className={selectClass}
                  value={packTemplateId}
                  onChange={(event) => setPackTemplateId(event.target.value)}
                >
                  <option value="">{t("selectPlaceholder")}</option>
                  {templates.map((template) => (
                    <option key={template.id} value={template.id}>{template.name}</option>
                  ))}
                </select>
              </div>
            ) : null}
          </div>
        ) : null}
        {variantId && !packTemplateId ? (
          <p className="text-xs text-amber-700 dark:text-amber-300">{t("posChooseTemplate")}</p>
        ) : null}

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className={labelClass} htmlFor="adjust-delta">
              {t("inventoryQuantityDelta")} ({t("unitPack")})
            </label>
            <NumericInput
              id="adjust-delta"
              className={inputClass}
              value={delta}
              onValueChange={(value) => {
                setDelta(value);
                setFormError(null);
              }}
              allowNegative
              placeholder="-2 yoki 3"
              required
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="adjust-reason">
              {t("inventoryReason")}
            </label>
            <select
              id="adjust-reason"
              className={selectClass}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            >
              {ADJUSTMENT_REASONS.map((code) => (
                <option key={code} value={code}>
                  {reasonLabel(code)}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className={labelClass} htmlFor="adjust-note">
            {t("inventoryNote")}
          </label>
          <input
            id="adjust-note"
            className={inputClass}
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
        </div>

        {formError || adjustmentMutation.isError ? (
          <p className={errorBannerClass}>
            {formError ??
              (adjustmentMutation.isError
                ? errorText(adjustmentMutation.error)
                : t("errorGeneric"))}
          </p>
        ) : null}

        <button
          type="submit"
          className={primaryButtonClass}
          disabled={
            adjustmentMutation.isPending ||
            !productId ||
            !delta.trim() ||
            Boolean(variantId && !packTemplateId)
          }
        >
          {adjustmentMutation.isPending ? t("commonSaving") : t("inventoryAdjustSubmit")}
        </button>
      </form>

      <section className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">
            {t("inventoryMovementsTitle")}
          </h2>
        </div>
        <div>
          <label className={labelClass} htmlFor="movement-type">
            {t("inventoryMovementFilterLabel")}
          </label>
          <select
            id="movement-type"
            className={selectClass}
            value={movementType}
            onChange={(event) => {
              setMovementType(event.target.value);
              setMovementCursors([null]);
              setMovementPageIndex(0);
            }}
          >
            <option value="">{t("inventoryMovementsFilterAll")}</option>
            {(
              ["purchase", "adjustment", "initial", "sale", "return"] satisfies MovementType[]
            ).map((type) => (
              <option key={type} value={type}>
                {movementLabel(type)}
              </option>
            ))}
          </select>
        </div>

        {movementsQuery.isPending ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
        ) : movementsQuery.isError ? (
          <div className={`${errorBannerClass} space-y-2`}>
            <p>{errorText(movementsQuery.error)}</p>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => void movementsQuery.refetch()}
            >
              {t("retry")}
            </button>
          </div>
        ) : movements.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-6 text-center text-xs text-slate-500 dark:text-slate-400">
            {t("inventoryMovementsEmpty")}
          </p>
        ) : (
          <div className="space-y-2">
            {movements.map((movement) => {
              const positive = Number(movement.quantity_delta) > 0;
              return (
                <div key={movement.id} className={`${cardClass} py-3`}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-50">
                        {movement.product.name}
                        {movement.variant?.color ? ` · ${movement.variant.color}` : ""}
                        {movement.pack_template?.name ? ` · ${movement.pack_template.name}` : ""}
                      </p>
                      {movement.composition_snapshot?.length ? (
                        <p className="text-[10px] text-slate-500 dark:text-slate-400">
                          {movement.composition_snapshot
                            .map((line) => `${line.size}: ${line.pairs}`)
                            .join(" · ")}
                        </p>
                      ) : null}
                      <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                        {formatDateTime(movement.created_at)} ·{" "}
                        {movementLabel(movement.movement_type)}
                        {movement.reason_code
                          ? ` · ${reasonLabel(movement.reason_code)}`
                          : ""}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 text-sm font-semibold ${
                        positive ? "text-emerald-700 dark:text-emerald-300" : "text-red-600 dark:text-red-400"
                      }`}
                    >
                      {signedQuantity(movement.quantity_delta)} {t("unitPack")}
                    </span>
                  </div>
                  {movement.note ? (
                    <p className={`${pillClass} mt-2`}>{movement.note}</p>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
        {!movementsQuery.isPending &&
        !movementsQuery.isError &&
        (movements.length > 0 || movementPageIndex > 0) ? (
          <div className="flex items-center justify-between gap-2 pt-1">
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={goToPreviousMovementPage}
              disabled={movementPageIndex === 0 || movementsQuery.isFetching}
            >
              {t("inventoryMovementsPrevious")}
            </button>
            <span className="text-xs text-slate-500 dark:text-slate-400">
              {t("inventoryMovementsPage")} {movementPageIndex + 1}
            </span>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={goToNextMovementPage}
              disabled={!hasNextMovementPage || movementsQuery.isFetching}
            >
              {t("inventoryMovementsNext")}
            </button>
          </div>
        ) : null}
      </section>
    </div>
  );
}
