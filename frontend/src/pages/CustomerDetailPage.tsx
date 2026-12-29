import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import {
  ApiError,
  getCustomer,
  getCustomerBalance,
  listCustomerPayments,
  listCustomerSales,
  requireAccessToken,
  updateCustomer,
} from "../lib/api";
import { formatDateTime } from "../lib/format";
import { paymentMethodLabel, saleStatusLabel, t } from "../lib/i18n";
import { formatUzs } from "../lib/money";
import {
  cardClass,
  errorBannerClass,
  pageTitleClass,
  secondaryButtonClass,
  successPillClass,
  warnPillClass,
} from "../lib/ui";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

function BalanceCell({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 p-3">
      <p className="text-[11px] text-slate-500 dark:text-slate-400">{label}</p>
      <p className="mt-0.5 text-sm font-semibold text-slate-900 dark:text-slate-50">{value}</p>
    </div>
  );
}

export function CustomerDetailPage() {
  const { customerId } = useParams<{ customerId: string }>();
  const queryClient = useQueryClient();

  const customerQuery = useQuery({
    queryKey: ["customer", customerId],
    queryFn: ({ signal }) => {
      if (!customerId) throw new Error("missing customer id");
      return getCustomer(requireAccessToken(), customerId, signal);
    },
    enabled: Boolean(customerId),
  });
  const balanceQuery = useQuery({
    queryKey: ["customer-balance", customerId],
    queryFn: ({ signal }) => {
      if (!customerId) throw new Error("missing customer id");
      return getCustomerBalance(requireAccessToken(), customerId, signal);
    },
    enabled: Boolean(customerId),
  });
  const salesQuery = useQuery({
    queryKey: ["customer-sales", customerId],
    queryFn: ({ signal }) => {
      if (!customerId) throw new Error("missing customer id");
      return listCustomerSales(requireAccessToken(), customerId, { limit: 100 }, signal);
    },
    enabled: Boolean(customerId),
  });
  const paymentsQuery = useQuery({
    queryKey: ["customer-payments", customerId],
    queryFn: ({ signal }) => {
      if (!customerId) throw new Error("missing customer id");
      return listCustomerPayments(requireAccessToken(), customerId, { limit: 100 }, signal);
    },
    enabled: Boolean(customerId),
  });

  const archiveMutation = useMutation({
    mutationFn: (archived: boolean) => {
      if (!customerId) throw new Error("missing customer id");
      return updateCustomer(requireAccessToken(), customerId, { is_archived: archived });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["customer", customerId] });
      void queryClient.invalidateQueries({ queryKey: ["customers"] });
      void queryClient.invalidateQueries({ queryKey: ["debtors"] });
    },
  });

  const customer = customerQuery.data;
  const balance = balanceQuery.data;
  const sales = salesQuery.data?.items ?? [];
  const payments = paymentsQuery.data?.items ?? [];

  if (customerQuery.isPending) {
    return <p className="py-6 text-center text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>;
  }
  if (customerQuery.isError || !customer) {
    return (
      <div className="space-y-3">
        <Link
          to="/customers"
          className={`${secondaryButtonClass} tap-target inline-flex items-center`}
        >
          {t("customersBack")}
        </Link>
        <div className={`${errorBannerClass} space-y-2`}>
          <p>{customerQuery.isError ? errorText(customerQuery.error) : t("errorGeneric")}</p>
          <button
            type="button"
            className={secondaryButtonClass}
            onClick={() => void customerQuery.refetch()}
          >
            {t("retry")}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h1 className={pageTitleClass}>{customer.name}</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {customer.phone ||
              (customer.telegram_username
                ? `@${customer.telegram_username}`
                : t("customersTelegramBadge"))}
          </p>
          {customer.telegram_linked_at ? (
            <span className={`${successPillClass} mt-1`}>{t("customersTelegramBadge")}</span>
          ) : null}
          {customer.note ? (
            <p className="mt-0.5 text-xs text-slate-400 dark:text-slate-400">{customer.note}</p>
          ) : null}
          {customer.is_archived ? (
            <span className={`${warnPillClass} mt-1`}>{t("customersArchivedBadge")}</span>
          ) : null}
        </div>
        <Link
          to="/customers"
          className={`${secondaryButtonClass} tap-target flex shrink-0 items-center`}
        >
          {t("customersBack")}
        </Link>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          className={secondaryButtonClass}
          disabled={archiveMutation.isPending}
          onClick={() => archiveMutation.mutate(!customer.is_archived)}
        >
          {customer.is_archived ? t("customersUnarchive") : t("customersArchive")}
        </button>
        {archiveMutation.isError ? (
          <p className={errorBannerClass}>{errorText(archiveMutation.error)}</p>
        ) : null}
      </div>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("customersBalanceTitle")}</h2>
        {balanceQuery.isPending ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
        ) : balanceQuery.isError || !balance ? (
          <div className={`${errorBannerClass} space-y-2`}>
            <p>{balanceQuery.isError ? errorText(balanceQuery.error) : t("errorGeneric")}</p>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => void balanceQuery.refetch()}
            >
              {t("retry")}
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-2">
            <BalanceCell label={t("customersSalesCount")} value={String(balance.sales_count)} />
            <BalanceCell
              label={t("customersTotalSales")}
              value={formatUzs(balance.total_sales)}
            />
            <BalanceCell label={t("customersPaidAmount")} value={formatUzs(balance.paid_amount)} />
            <BalanceCell
              label={t("customersRefundedAmount")}
              value={formatUzs(balance.refunded_amount)}
            />
            <div className="col-span-2 rounded-xl bg-amber-50 dark:bg-amber-500/10 p-3">
              <p className="text-[11px] text-amber-700 dark:text-amber-300">{t("customersOutstanding")}</p>
              <p className="mt-0.5 text-base font-semibold text-amber-900 dark:text-amber-100">
                {formatUzs(balance.outstanding)}
              </p>
            </div>
          </div>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("customersSalesHistory")}</h2>
        {salesQuery.isPending ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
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
          <p className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-4 text-center text-xs text-slate-500 dark:text-slate-400">
            {t("customersSalesEmpty")}
          </p>
        ) : (
          <div className="space-y-2">
            {sales.map((sale) => (
              <div
                key={sale.id}
                className={`${cardClass} flex items-center justify-between gap-3 py-3`}
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-50">{sale.number}</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {formatDateTime(sale.created_at)} · {saleStatusLabel(sale.status)}
                  </p>
                  <p className="text-xs text-slate-600 dark:text-slate-300">
                    {t("salesTotal")}: {formatUzs(sale.total_amount)}
                    {Number(sale.outstanding) > 0 ? (
                      <span className="text-amber-800 dark:text-amber-200">
                        {" "}
                        · {t("salesOutstanding")}: {formatUzs(sale.outstanding)}
                      </span>
                    ) : null}
                  </p>
                </div>
                <Link
                  to={`/sales/${sale.id}`}
                  className={`${secondaryButtonClass} tap-target flex shrink-0 items-center`}
                >
                  {Number(sale.outstanding) > 0 ? t("salesAddPayment") : t("salesDetails")}
                </Link>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("customersPaymentsHistory")}</h2>
        {paymentsQuery.isPending ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
        ) : paymentsQuery.isError ? (
          <div className={`${errorBannerClass} space-y-2`}>
            <p>{errorText(paymentsQuery.error)}</p>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => void paymentsQuery.refetch()}
            >
              {t("retry")}
            </button>
          </div>
        ) : payments.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-4 text-center text-xs text-slate-500 dark:text-slate-400">
            {t("customersPaymentsEmpty")}
          </p>
        ) : (
          <div className="space-y-2">
            {payments.map((payment) => (
              <div
                key={payment.id}
                className={`${cardClass} flex items-start justify-between gap-3 py-3 text-xs`}
              >
                <div className="min-w-0">
                  <Link
                    to={`/sales/${payment.sale_id}`}
                    className="font-medium text-slate-900 dark:text-slate-50 underline-offset-2 hover:underline"
                  >
                    {payment.sale_number}
                  </Link>
                  <p className="text-slate-500 dark:text-slate-400">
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
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
