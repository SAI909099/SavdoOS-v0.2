import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";

import { NumericInput } from "../components/NumericInput";
import { ReceiptView } from "../features/pos/ReceiptView";
import {
  ApiError,
  addSalePayment,
  getSale,
  getSaleReceipt,
  listDebtors,
  listSalesByCustomer,
  requireAccessToken,
  reversePayment,
  type PaymentMethod,
  type SaleStatus,
} from "../lib/api";
import { formatDateTime, formatQuantity } from "../lib/format";
import {
  discountTypeLabel,
  paymentMethodLabel,
  pricingModeLabel,
  saleStatusLabel,
  saleTypeLabel,
  t,
} from "../lib/i18n";
import { newOperationId } from "../lib/ids";
import { formatUzs } from "../lib/money";
import { formatCents, parseMoneyToCents } from "../lib/sale-math";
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
  warnPillClass,
} from "../lib/ui";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

const dangerPill =
  "inline-flex items-center rounded-full bg-red-50 dark:bg-red-500/10 px-2 py-0.5 text-[11px] font-medium text-red-700 dark:text-red-300";

function StatusPill({ status }: { status: SaleStatus }) {
  const tone =
    status === "completed" ? pillClass : status === "returned" ? dangerPill : warnPillClass;
  return <span className={tone}>{saleStatusLabel(status)}</span>;
}

const STATUS_FILTERS: SaleStatus[] = ["completed", "returned_partially", "returned"];
const PAGE_SIZE_OPTIONS = [10, 20, 30, 40, 50] as const;

export function SalesPage() {
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const query = deferredSearch.trim();
  const [status, setStatus] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [pageSize, setPageSize] = useState(20);
  const [pageCursors, setPageCursors] = useState<Array<string | null>>([null]);
  const [pageIndex, setPageIndex] = useState(0);
  const pageCursor = pageCursors[pageIndex] ?? null;

  const resetPagination = () => {
    setPageCursors([null]);
    setPageIndex(0);
  };

  const salesQuery = useQuery({
    queryKey: ["sales", query, status, dateFrom, dateTo, pageSize, pageCursor],
    queryFn: ({ signal }) =>
      listSalesByCustomer(
        requireAccessToken(),
        {
          q: query || undefined,
          status: status ? (status as SaleStatus) : undefined,
          from: dateFrom || undefined,
          to: dateTo || undefined,
          cursor: pageCursor ?? undefined,
          limit: pageSize,
        },
        signal,
      ),
  });
  const debtorsQuery = useQuery({
    queryKey: ["debtors"],
    queryFn: ({ signal }) => listDebtors(requireAccessToken(), signal),
  });

  const sales = salesQuery.data?.items ?? [];
  const salesPageInfo = salesQuery.data?.page ?? {
    next_cursor: null,
    has_more: false,
  };
  const hasNextSalesPage = salesPageInfo.has_more && salesPageInfo.next_cursor !== null;
  const debtors = debtorsQuery.data ?? [];
  const hasActiveFilters = Boolean(search.trim() || status || dateFrom || dateTo);

  const goToNextSalesPage = () => {
    if (!hasNextSalesPage || salesPageInfo.next_cursor === null) return;
    const nextCursor = salesPageInfo.next_cursor;
    setPageCursors((current) => {
      const next = current.slice(0, pageIndex + 1);
      next[pageIndex + 1] = nextCursor;
      return next;
    });
    setPageIndex(pageIndex + 1);
  };

  const goToPreviousSalesPage = () => {
    if (pageIndex === 0) return;
    setPageIndex(pageIndex - 1);
  };

  const clearFilters = () => {
    setSearch("");
    setStatus("");
    setDateFrom("");
    setDateTo("");
    resetPagination();
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h1 className={pageTitleClass}>{t("salesTitle")}</h1>
        <Link to="/" className={`${secondaryButtonClass} tap-target flex items-center`}>
          {t("navPos")}
        </Link>
      </div>

      <section className={`${cardClass} space-y-2`}>
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("salesDebtorsTitle")}</h2>
          <span className={debtors.length > 0 ? warnPillClass : pillClass}>
            {debtors.length}
          </span>
        </div>
        {debtorsQuery.isPending ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
        ) : debtorsQuery.isError ? (
          <div className={`${errorBannerClass} space-y-2`}>
            <p>{errorText(debtorsQuery.error)}</p>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => void debtorsQuery.refetch()}
            >
              {t("retry")}
            </button>
          </div>
        ) : debtors.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">{t("salesDebtorsEmpty")}</p>
        ) : (
          <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
            {debtors.map((debtor) => (
              <Link
                key={debtor.customer_id}
                to={`/customers/${debtor.customer_id}`}
                className="flex items-center justify-between gap-3 rounded-xl bg-amber-50 dark:bg-amber-500/10 px-3 py-2 transition hover:bg-amber-100 dark:hover:bg-amber-500/15"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-50">{debtor.name}</p>
                  <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                    {debtor.phone} · {debtor.sales_count} {t("salesDebtorSalesUnit")}
                    {debtor.is_archived ? ` · ${t("customersArchivedBadge")}` : ""}
                  </p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="text-sm font-semibold text-amber-900 dark:text-amber-100">
                    {formatUzs(debtor.outstanding)}
                  </p>
                  <p className="text-[11px] font-medium text-amber-700 dark:text-amber-300">{t("salesOutstanding")}</p>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>

      <section className={`${cardClass} space-y-3`}>
        <input
          type="search"
          className={inputClass}
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            resetPagination();
          }}
          placeholder={t("salesSearchPlaceholder")}
          aria-label={t("salesSearchPlaceholder")}
        />
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className={labelClass} htmlFor="sales-date-from">
              {t("salesDateFrom")}
            </label>
            <input
              id="sales-date-from"
              type="date"
              className={inputClass}
              value={dateFrom}
              max={dateTo || undefined}
              onChange={(event) => {
                setDateFrom(event.target.value);
                resetPagination();
              }}
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="sales-date-to">
              {t("salesDateTo")}
            </label>
            <input
              id="sales-date-to"
              type="date"
              className={inputClass}
              value={dateTo}
              min={dateFrom || undefined}
              onChange={(event) => {
                setDateTo(event.target.value);
                resetPagination();
              }}
            />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className={labelClass} htmlFor="sales-status-filter">
              {t("salesStatusFilter")}
            </label>
            <select
              id="sales-status-filter"
              className={selectClass}
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                resetPagination();
              }}
            >
              <option value="">{t("salesStatusAll")}</option>
              {STATUS_FILTERS.map((value) => (
                <option key={value} value={value}>
                  {saleStatusLabel(value)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className={labelClass} htmlFor="sales-page-size">
              {t("salesPageSize")}
            </label>
            <select
              id="sales-page-size"
              className={selectClass}
              value={pageSize}
              onChange={(event) => {
                setPageSize(Number(event.target.value));
                resetPagination();
              }}
            >
              {PAGE_SIZE_OPTIONS.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </div>
        </div>
        {hasActiveFilters ? (
          <button
            type="button"
            className={secondaryButtonClass}
            onClick={clearFilters}
          >
            {t("salesClearFilters")}
          </button>
        ) : null}
      </section>

      {salesQuery.isPending ? (
        <p className="py-6 text-center text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
      ) : salesQuery.isError ? (
        <div className={`${errorBannerClass} space-y-2`}>
          <p>{errorText(salesQuery.error)}</p>
          <button
            type="button"
            className={secondaryButtonClass}
            onClick={() => void salesQuery.refetch()}
          >
            {t("retry")}
          </button>
        </div>
      ) : sales.length === 0 ? (
        <p className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-6 text-center text-xs text-slate-500 dark:text-slate-400">
          {t("salesEmpty")}
        </p>
      ) : (
        <div className="space-y-2">
          {sales.map((sale) => {
            const customerName = sale.customer_name ?? t("salesCustomerNone");
            return (
              <article
                key={sale.customer_id ?? "walk-in"}
                className={`${cardClass} space-y-2`}
              >
                <div className="min-w-0">
                  {sale.customer_id ? (
                    <Link
                      to={`/customers/${sale.customer_id}`}
                      className="block truncate text-sm font-semibold text-slate-900 dark:text-slate-50 underline-offset-2 hover:underline"
                    >
                      {customerName}
                    </Link>
                  ) : (
                    <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-50">
                      {customerName}
                    </p>
                  )}
                  <p className="mt-0.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
                    {sale.customer_phone ? `${sale.customer_phone} · ` : ""}
                    {sale.sales_count} {t("salesDebtorSalesUnit")} · {t("salesLastPurchase")}:{" "}
                    {formatDateTime(sale.last_sale_at)}
                  </p>
                </div>
                <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-slate-600 dark:text-slate-300">
                  <span>
                    {t("salesTotal")}: {formatUzs(sale.total_amount)}
                  </span>
                  <span>
                    {t("salesPaid")}: {formatUzs(sale.paid_amount)}
                  </span>
                  {Number(sale.outstanding) > 0 ? (
                    <span className="font-medium text-amber-800 dark:text-amber-200">
                      {t("salesOutstanding")}: {formatUzs(sale.outstanding)}
                    </span>
                  ) : null}
                </div>
                <div className="flex justify-end">
                  {sale.customer_id ? (
                    <Link
                      to={`/customers/${sale.customer_id}`}
                      className={`${secondaryButtonClass} inline-flex items-center`}
                    >
                      {t("salesCustomerDetails")}
                    </Link>
                  ) : sale.last_sale_id ? (
                    <Link
                      to={`/sales/${sale.last_sale_id}`}
                      className={`${secondaryButtonClass} inline-flex items-center`}
                    >
                      {t("salesDetails")}
                    </Link>
                  ) : null}
                </div>
              </article>
            );
          })}
        </div>
      )}

      {!salesQuery.isPending &&
      !salesQuery.isError &&
      (sales.length > 0 || pageIndex > 0) ? (
        <div className="flex items-center justify-between gap-2">
          <button
            type="button"
            className={secondaryButtonClass}
            onClick={goToPreviousSalesPage}
            disabled={pageIndex === 0 || salesQuery.isFetching}
          >
            {t("salesPrevious")}
          </button>
          <span className="text-xs text-slate-500 dark:text-slate-400">
            {t("salesPage")} {pageIndex + 1}
          </span>
          <button
            type="button"
            className={secondaryButtonClass}
            onClick={goToNextSalesPage}
            disabled={!hasNextSalesPage || salesQuery.isFetching}
          >
            {t("salesNext")}
          </button>
        </div>
      ) : null}
    </div>
  );
}

interface PaymentAttempt {
  snapshot: string;
  operationId: string;
}

export function SaleDetailPage() {
  const { saleId } = useParams<{ saleId: string }>();
  const queryClient = useQueryClient();
  const [showReceipt, setShowReceipt] = useState(false);
  const [payMethod, setPayMethod] = useState<PaymentMethod>("cash");
  const [payAmount, setPayAmount] = useState("");
  const [payAmountTouched, setPayAmountTouched] = useState(false);
  const [payError, setPayError] = useState<string | null>(null);
  const payAttempt = useRef<PaymentAttempt | null>(null);
  const [reversingId, setReversingId] = useState<string | null>(null);
  const [reverseReason, setReverseReason] = useState("");
  const [reverseError, setReverseError] = useState<string | null>(null);

  const saleQuery = useQuery({
    queryKey: ["sale", saleId],
    queryFn: ({ signal }) => {
      if (!saleId) throw new Error("missing sale id");
      return getSale(requireAccessToken(), saleId, signal);
    },
    enabled: Boolean(saleId),
  });

  const receiptQuery = useQuery({
    queryKey: ["sale-receipt", saleId],
    queryFn: ({ signal }) => {
      if (!saleId) throw new Error("missing sale id");
      return getSaleReceipt(requireAccessToken(), saleId, signal);
    },
    enabled: showReceipt && Boolean(saleId),
  });

  const sale = saleQuery.data;
  const payAmountValue =
    payAmountTouched || !sale || Number(sale.outstanding) <= 0
      ? payAmount
      : sale.outstanding;

  const invalidateSaleRelated = () => {
    for (const key of [
      "sale",
      "sale-receipt",
      "sales",
      "payments",
      "customers",
      "customer-balance",
      "debtors",
    ]) {
      void queryClient.invalidateQueries({ queryKey: [key] });
    }
  };

  const paymentMutation = useMutation({
    mutationFn: (input: { operationId: string; method: PaymentMethod; amount: string }) => {
      if (!saleId) throw new Error("missing sale id");
      return addSalePayment(requireAccessToken(), saleId, input.operationId, {
        operation_id: input.operationId,
        method: input.method,
        amount: input.amount,
      });
    },
    onSuccess: () => {
      payAttempt.current = null;
      setPayAmountTouched(false);
      setPayAmount("");
      setPayError(null);
      invalidateSaleRelated();
    },
    onError: (error) => setPayError(errorText(error)),
  });

  const reverseMutation = useMutation({
    mutationFn: (input: { paymentId: string; reason: string }) =>
      reversePayment(requireAccessToken(), input.paymentId, input.reason),
    onSuccess: () => {
      setReversingId(null);
      setReverseReason("");
      setReverseError(null);
      invalidateSaleRelated();
    },
    onError: (error) => setReverseError(errorText(error)),
  });

  const handleAddPayment = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPayError(null);
    const raw = payAmountValue.trim();
    const cents = parseMoneyToCents(raw);
    if (cents === null || cents <= 0n) {
      setPayError(t("posErrPaymentInvalid"));
      return;
    }
    const snapshot = `${saleId ?? ""}|${payMethod}|${formatCents(cents)}`;
    if (payAttempt.current?.snapshot !== snapshot) {
      payAttempt.current = { snapshot, operationId: newOperationId() };
    }
    const operationId = payAttempt.current.operationId;
    paymentMutation.mutate({ operationId, method: payMethod, amount: formatCents(cents) });
  };

  const confirmReverse = (paymentId: string) => {
    setReverseError(null);
    if (!reverseReason.trim()) {
      setReverseError(t("salesReverseReason"));
      return;
    }
    reverseMutation.mutate({ paymentId, reason: reverseReason.trim() });
  };

  if (saleQuery.isPending) {
    return <p className="py-6 text-center text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>;
  }
  if (saleQuery.isError || !sale) {
    return (
      <div className="space-y-3">
        <Link to="/sales" className={`${secondaryButtonClass} tap-target inline-flex items-center`}>
          {t("salesBack")}
        </Link>
        <div className={`${errorBannerClass} space-y-2`}>
          <p>{saleQuery.isError ? errorText(saleQuery.error) : t("errorGeneric")}</p>
          <button
            type="button"
            className={secondaryButtonClass}
            onClick={() => void saleQuery.refetch()}
          >
            {t("retry")}
          </button>
        </div>
      </div>
    );
  }

  const payments = sale.payments;
  const reversedPaymentIds = new Set(
    payments
      .map((payment) => payment.reversal_of_id)
      .filter((value): value is string => Boolean(value)),
  );
  const canAcceptPayment = Number(sale.outstanding) > 0 && sale.status !== "returned";

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <h1 className={pageTitleClass}>{sale.number}</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {formatDateTime(sale.created_at)} · {saleTypeLabel(sale.sale_type)}
          </p>
        </div>
        <Link to="/sales" className={`${secondaryButtonClass} tap-target flex items-center`}>
          {t("salesBack")}
        </Link>
      </div>

      <section className={`${cardClass} space-y-2`}>
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-medium text-slate-900 dark:text-slate-50">
            {sale.customer_name ?? t("salesCustomerNone")}
          </span>
          <StatusPill status={sale.status} />
        </div>
        {sale.customer_phone ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">{sale.customer_phone}</p>
        ) : null}
        {sale.created_by_name ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {t("receiptCashier")}: {sale.created_by_name}
          </p>
        ) : null}
        {sale.note ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {t("receiptNote")}: {sale.note}
          </p>
        ) : null}
      </section>

      <section className={`${cardClass} space-y-2`}>
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("salesItems")}</h2>
        <ul className="space-y-2">
          {sale.items.map((item) => (
            <li key={item.id} className="text-xs">
              <div className="flex items-start justify-between gap-2">
                <span className="min-w-0 font-medium text-slate-900 dark:text-slate-50">{item.product_name}</span>
                <span className="shrink-0 font-semibold text-slate-900 dark:text-slate-50">
                  {formatUzs(item.line_total)}
                </span>
              </div>
              {item.variant?.color || item.pack_template?.name ? (
                <p className="text-[10px] text-slate-500 dark:text-slate-400">
                  {[item.variant?.color, item.pack_template?.name].filter(Boolean).join(" · ")}
                </p>
              ) : null}
              {item.composition_snapshot?.length ? (
                <p className="text-[10px] text-slate-500 dark:text-slate-400">
                  {item.composition_snapshot.map((line) => `${line.size}: ${line.pairs}`).join(" · ")}
                </p>
              ) : null}
              <p className="text-slate-500 dark:text-slate-400">
                {formatQuantity(item.quantity)} {item.unit_name} × {formatUzs(item.unit_price)} ·{" "}
                {pricingModeLabel(item.pricing_mode)}
                {Number(item.discount_amount) > 0
                  ? ` · ${discountTypeLabel(item.discount_type)} −${formatUzs(item.discount_amount)}`
                  : ""}
              </p>
            </li>
          ))}
        </ul>
        <div className="space-y-1 border-t border-dashed border-slate-200 dark:border-slate-800 pt-2 text-xs">
          <div className="flex justify-between gap-2">
            <span className="text-slate-600 dark:text-slate-300">{t("receiptSubtotal")}</span>
            <span className="text-slate-800 dark:text-slate-200">{formatUzs(sale.subtotal)}</span>
          </div>
          {Number(sale.line_discount_amount) > 0 ? (
            <div className="flex justify-between gap-2">
              <span className="text-slate-600 dark:text-slate-300">{t("receiptLineDiscount")}</span>
              <span className="text-slate-800 dark:text-slate-200">−{formatUzs(sale.line_discount_amount)}</span>
            </div>
          ) : null}
          {Number(sale.sale_discount_amount) > 0 ? (
            <div className="flex justify-between gap-2">
              <span className="text-slate-600 dark:text-slate-300">{t("receiptSaleDiscount")}</span>
              <span className="text-slate-800 dark:text-slate-200">−{formatUzs(sale.sale_discount_amount)}</span>
            </div>
          ) : null}
          <div className="flex justify-between gap-2 text-sm font-semibold text-slate-900 dark:text-slate-50">
            <span>{t("salesTotal")}</span>
            <span>{formatUzs(sale.total_amount)}</span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-slate-600 dark:text-slate-300">{t("salesPaid")}</span>
            <span className="text-slate-800 dark:text-slate-200">{formatUzs(sale.paid_amount)}</span>
          </div>
          {Number(sale.refunded_amount) > 0 ? (
            <div className="flex justify-between gap-2">
              <span className="text-slate-600 dark:text-slate-300">{t("receiptRefunded")}</span>
              <span className="text-slate-800 dark:text-slate-200">{formatUzs(sale.refunded_amount)}</span>
            </div>
          ) : null}
          <div className="flex justify-between gap-2 font-semibold">
            <span className="text-slate-700 dark:text-slate-200">{t("salesOutstanding")}</span>
            <span className={Number(sale.outstanding) > 0 ? "text-amber-800 dark:text-amber-200" : "text-slate-900 dark:text-slate-50"}>
              {formatUzs(sale.outstanding)}
            </span>
          </div>
        </div>
      </section>

      <section className={`${cardClass} space-y-3`}>
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("salesPayments")}</h2>
        {payments.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">{t("salesPaymentsEmpty")}</p>
        ) : (
          <ul className="space-y-2">
            {payments.map((payment) => {
              const alreadyReversed =
                payment.is_reversal || reversedPaymentIds.has(payment.id);
              return (
                <li key={payment.id} className="rounded-xl bg-slate-50 dark:bg-slate-900/60 p-3 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-medium text-slate-900 dark:text-slate-50">
                        {paymentMethodLabel(payment.method)} · {formatDateTime(payment.paid_at)}
                      </p>
                      {payment.is_reversal ? (
                        <span className={`${warnPillClass} mt-1`}>{t("salesReversed")}</span>
                      ) : null}
                      {payment.reason ? (
                        <p className="mt-1 text-slate-500 dark:text-slate-400">
                          {t("salesReversalReason")}: {payment.reason}
                        </p>
                      ) : null}
                    </div>
                    <span className="shrink-0 font-semibold text-slate-900 dark:text-slate-50">
                      {payment.is_reversal ? "−" : ""}
                      {formatUzs(payment.amount)}
                    </span>
                  </div>
                  {!alreadyReversed ? (
                    reversingId === payment.id ? (
                      <div className="mt-2 space-y-2">
                        <label className={labelClass} htmlFor={`reverse-reason-${payment.id}`}>
                          {t("salesReverseReason")}
                        </label>
                        <input
                          id={`reverse-reason-${payment.id}`}
                          className={inputClass}
                          value={reverseReason}
                          onChange={(event) => setReverseReason(event.target.value)}
                        />
                        {reverseError ? <p className={errorBannerClass}>{reverseError}</p> : null}
                        <div className="flex gap-2">
                          <button
                            type="button"
                            className={dangerButtonClass}
                            disabled={reverseMutation.isPending}
                            onClick={() => confirmReverse(payment.id)}
                          >
                            {t("salesReverseConfirm")}
                          </button>
                          <button
                            type="button"
                            className={secondaryButtonClass}
                            onClick={() => {
                              setReversingId(null);
                              setReverseReason("");
                              setReverseError(null);
                            }}
                          >
                            {t("salesReverseCancel")}
                          </button>
                        </div>
                      </div>
                    ) : (
                      <button
                        type="button"
                        className={`${dangerButtonClass} mt-2`}
                        onClick={() => {
                          setReversingId(payment.id);
                          setReverseReason("");
                          setReverseError(null);
                        }}
                      >
                        {t("salesReverse")}
                      </button>
                    )
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}

        {canAcceptPayment ? (
          <form className="space-y-2 border-t border-slate-200 dark:border-slate-800 pt-3" onSubmit={handleAddPayment}>
            <h3 className="text-xs font-semibold text-slate-700 dark:text-slate-200">{t("salesAddPayment")}</h3>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className={labelClass} htmlFor="sale-payment-method">
                  {t("posPaymentMethod")}
                </label>
                <select
                  id="sale-payment-method"
                  className={selectClass}
                  value={payMethod}
                  onChange={(event) => setPayMethod(event.target.value as PaymentMethod)}
                >
                  <option value="cash">{t("paymentCash")}</option>
                  <option value="card">{t("paymentCard")}</option>
                </select>
              </div>
              <div>
                <label className={labelClass} htmlFor="sale-payment-amount">
                  {t("posPaymentAmount")}
                </label>
                <NumericInput
                  id="sale-payment-amount"
                  className={inputClass}
                  value={payAmountValue}
                  onValueChange={(value) => {
                    setPayAmountTouched(true);
                    setPayAmount(value);
                  }}
                  kind="decimal"
                  inputMode="decimal"
                />
              </div>
            </div>
            {payError ? <p className={errorBannerClass}>{payError}</p> : null}
            <button
              type="submit"
              className={primaryButtonClass}
              disabled={paymentMutation.isPending || !payAmountValue.trim()}
            >
              {paymentMutation.isPending ? t("commonSaving") : t("salesAddPayment")}
            </button>
            <p className="text-[11px] text-slate-400 dark:text-slate-400">
              {t("salesOutstanding")}: {formatUzs(sale.outstanding)}
            </p>
          </form>
        ) : null}
      </section>

      <section className="space-y-2">
        <button
          type="button"
          className={secondaryButtonClass}
          onClick={() => setShowReceipt((value) => !value)}
        >
          {showReceipt ? t("salesHideReceipt") : t("salesReceipt")}
        </button>
        {showReceipt ? (
          receiptQuery.isPending ? (
            <p className="py-4 text-center text-sm text-slate-500 dark:text-slate-400">{t("posReceiptLoading")}</p>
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
          ) : null
        ) : null}
      </section>
    </div>
  );
}
