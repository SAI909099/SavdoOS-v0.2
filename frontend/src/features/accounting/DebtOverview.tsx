import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { AppIcon } from "../../components/AppIcon";
import {
  ApiError,
  getAnalyticsDebts,
  listPurchases,
  requireAccessToken,
  type AnalyticsMetrics,
  type Debtor,
} from "../../lib/api";
import { CustomerDebtPaymentPanel } from "./CustomerDebtPaymentPanel";
import { PurchaseHistoryCard } from "../purchases/PurchaseHistoryCard";
import { t } from "../../lib/i18n";
import { formatUzs } from "../../lib/money";
import { cardClass, errorBannerClass, secondaryButtonClass } from "../../lib/ui";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

export function DebtOverview({ metrics }: { metrics: AnalyticsMetrics }) {
  const [open, setOpen] = useState(false);
  const [showReceivables, setShowReceivables] = useState(false);
  const [selectedDebtor, setSelectedDebtor] = useState<Debtor | null>(null);
  const [showPayments, setShowPayments] = useState(false);
  const debtsQuery = useQuery({
    queryKey: ["analytics", "debts"],
    queryFn: ({ signal }) => getAnalyticsDebts(requireAccessToken(), signal),
    enabled: open || showReceivables,
  });
  const unpaidPurchasesQuery = useQuery({
    queryKey: ["purchases"],
    queryFn: ({ signal }) => listPurchases(requireAccessToken(), signal),
    enabled: showPayments,
  });
  const debts = debtsQuery.data;
  const unpaidPurchases = (unpaidPurchasesQuery.data ?? []).filter(
    (purchase) => Number(purchase.outstanding) > 0,
  );

  return (
    <section aria-label={t("accountingDebtsTitle")} className={`${cardClass} space-y-3`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold tracking-tight text-slate-900 dark:text-slate-50">
            {t("accountingDebtsTitle")}
          </h2>
          <p className="mt-1 text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">
            {t("accountingDebtsHint")}
          </p>
        </div>
        <button
          type="button"
          aria-expanded={open}
          aria-controls="debt-overview-details"
          className={`${secondaryButtonClass} inline-flex shrink-0 items-center gap-1`}
          onClick={() => setOpen((value) => !value)}
        >
          {open ? t("accountingDebtDetailsHide") : t("accountingDebtDetailsShow")}
          <AppIcon
            name="chevronDown"
            className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`}
          />
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="min-w-0 rounded-2xl bg-emerald-50 p-3 dark:bg-emerald-500/10">
          <p className="text-[10px] font-medium leading-tight text-emerald-800 dark:text-emerald-300">
            {t("accountingReceivablesLabel")}
          </p>
          <p className="mt-1.5 break-words text-sm font-semibold leading-tight text-emerald-950 tabular-nums dark:text-emerald-100">
            {formatUzs(metrics.receivables_current)}
          </p>
          <button
            type="button"
            aria-expanded={showReceivables}
            aria-controls="accounting-debt-receivables"
            className="tap-target mt-3 inline-flex w-full items-center justify-center rounded-xl bg-emerald-600 px-2 py-2.5 text-[11px] font-semibold text-white transition hover:bg-emerald-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 dark:bg-emerald-400 dark:text-slate-950 dark:hover:bg-emerald-300"
            onClick={() => {
              setShowReceivables((value) => !value);
              setSelectedDebtor(null);
            }}
          >
            {t("accountingTakeDebt")}
          </button>
        </div>
        <div className="min-w-0 rounded-2xl bg-amber-50 p-3 dark:bg-amber-500/10">
          <p className="text-[10px] font-medium leading-tight text-amber-800 dark:text-amber-200">
            {t("accountingPayablesLabel")}
          </p>
          <p className="mt-1.5 break-words text-sm font-semibold leading-tight text-amber-950 tabular-nums dark:text-amber-100">
            {formatUzs(metrics.payables_current)}
          </p>
          <button
            type="button"
            aria-expanded={showPayments}
            aria-controls="accounting-debt-payments"
            className="tap-target mt-3 inline-flex w-full items-center justify-center rounded-xl bg-amber-500 px-2 py-2.5 text-[11px] font-semibold text-slate-950 transition hover:bg-amber-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-500/50"
            onClick={() => setShowPayments((value) => !value)}
          >
            {t("accountingPayDebt")}
          </button>
        </div>
      </div>
      <p className="text-[10px] leading-relaxed text-slate-500 dark:text-slate-400">
        {t("accountingTakeDebtHint")}
      </p>

      {showReceivables ? (
        <div
          id="accounting-debt-receivables"
          className="space-y-3 rounded-2xl border border-emerald-200/80 bg-emerald-50/50 p-3 dark:border-emerald-500/20 dark:bg-emerald-500/[0.04]"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <h3 className="text-xs font-semibold text-slate-900 dark:text-slate-50">
                {t("accountingReceivablesLabel")}
              </h3>
              <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500 dark:text-slate-400">
                {t("accountingCollectDebtHint")}
              </p>
            </div>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => {
                setShowReceivables(false);
                setSelectedDebtor(null);
              }}
            >
              {t("commonClose")}
            </button>
          </div>
          {debtsQuery.isPending ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
          ) : debtsQuery.isError ? (
            <div className={`${errorBannerClass} space-y-2`}>
              <p>{errorText(debtsQuery.error)}</p>
              <button
                type="button"
                className={secondaryButtonClass}
                onClick={() => void debtsQuery.refetch()}
              >
                {t("retry")}
              </button>
            </div>
          ) : debts ? (
            <>
              {debts.receivables.length === 0 ? (
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {t("accountingReceivablesEmpty")}
                </p>
              ) : (
                <ul className="space-y-1.5">
                  {debts.receivables.map((debtor) => {
                    const selected = selectedDebtor?.customer_id === debtor.customer_id;
                    return (
                      <li
                        key={debtor.customer_id}
                        className={`space-y-2 rounded-xl px-3 py-2 ${
                          selected
                            ? "bg-white ring-1 ring-emerald-400 dark:bg-slate-900"
                            : "bg-white/80 dark:bg-slate-900/70"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-3">
                          <div className="min-w-0">
                            <Link
                              to={`/customers/${debtor.customer_id}`}
                              className="block truncate text-xs font-semibold text-slate-900 underline-offset-2 hover:underline dark:text-slate-50"
                            >
                              {debtor.name}
                            </Link>
                            <p className="mt-0.5 truncate text-[10px] text-slate-500 dark:text-slate-400">
                              {debtor.phone ? `${debtor.phone} · ` : ""}
                              {debtor.sales_count} {t("salesDebtorSalesUnit")}
                            </p>
                          </div>
                          <span className="shrink-0 text-xs font-semibold text-emerald-800 tabular-nums dark:text-emerald-300">
                            {formatUzs(debtor.outstanding)}
                          </span>
                        </div>
                        <button
                          type="button"
                          className={`${secondaryButtonClass} w-full`}
                          aria-pressed={selected}
                          onClick={() => setSelectedDebtor(debtor)}
                        >
                          {t("accountingCollectDebt")}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
              {selectedDebtor ? (
                <CustomerDebtPaymentPanel
                  key={selectedDebtor.customer_id}
                  debtor={selectedDebtor}
                  onClose={() => setSelectedDebtor(null)}
                />
              ) : null}
            </>
          ) : null}
        </div>
      ) : null}

      {showPayments ? (
        <div
          id="accounting-debt-payments"
          className="space-y-3 rounded-2xl border border-amber-200/80 bg-amber-50/50 p-3 dark:border-amber-500/20 dark:bg-amber-500/[0.04]"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <h3 className="text-xs font-semibold text-slate-900 dark:text-slate-50">
                {t("accountingPayDebt")}
              </h3>
              <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500 dark:text-slate-400">
                {t("accountingPayDebtHint")}
              </p>
            </div>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => setShowPayments(false)}
            >
              {t("commonClose")}
            </button>
          </div>
          {unpaidPurchasesQuery.isPending ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
          ) : unpaidPurchasesQuery.isError ? (
            <div className={`${errorBannerClass} space-y-2`}>
              <p>{errorText(unpaidPurchasesQuery.error)}</p>
              <button
                type="button"
                className={secondaryButtonClass}
                onClick={() => void unpaidPurchasesQuery.refetch()}
              >
                {t("retry")}
              </button>
            </div>
          ) : unpaidPurchases.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {t("accountingNoOutstandingPurchases")}
            </p>
          ) : (
            <div className="space-y-3">
              {unpaidPurchases.map((purchase) => (
                <PurchaseHistoryCard key={purchase.id} purchase={purchase} />
              ))}
            </div>
          )}
        </div>
      ) : null}

      {open ? (
        <div
          id="debt-overview-details"
          className="space-y-3 border-t border-slate-100 pt-3 dark:border-slate-800"
          aria-busy={debtsQuery.isFetching}
        >
          {debtsQuery.isPending ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
          ) : debtsQuery.isError ? (
            <div className={`${errorBannerClass} space-y-2`}>
              <p>{errorText(debtsQuery.error)}</p>
              <button
                type="button"
                className={secondaryButtonClass}
                onClick={() => void debtsQuery.refetch()}
              >
                {t("retry")}
              </button>
            </div>
          ) : debts ? (
            <>
              <div className="space-y-2">
                <h3 className="text-xs font-semibold text-slate-800 dark:text-slate-200">
                  {t("accountingReceivablesLabel")}
                </h3>
                {debts.receivables.length === 0 ? (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t("accountingReceivablesEmpty")}
                  </p>
                ) : (
                  <ul className="space-y-1.5">
                    {debts.receivables.map((debtor) => (
                      <li
                        key={debtor.customer_id}
                        className="flex items-center justify-between gap-3 rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-950/50"
                      >
                        <div className="min-w-0">
                          <Link
                            to={`/customers/${debtor.customer_id}`}
                            className="block truncate text-xs font-semibold text-slate-900 underline-offset-2 hover:underline dark:text-slate-50"
                          >
                            {debtor.name}
                          </Link>
                          <p className="mt-0.5 truncate text-[10px] text-slate-500 dark:text-slate-400">
                            {debtor.phone ? `${debtor.phone} · ` : ""}
                            {debtor.sales_count} {t("salesDebtorSalesUnit")}
                          </p>
                        </div>
                        <span className="shrink-0 text-xs font-semibold text-emerald-800 tabular-nums dark:text-emerald-300">
                          {formatUzs(debtor.outstanding)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="space-y-2">
                <h3 className="text-xs font-semibold text-slate-800 dark:text-slate-200">
                  {t("accountingPayablesLabel")}
                </h3>
                {debts.payables.length === 0 ? (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t("accountingPayablesEmpty")}
                  </p>
                ) : (
                  <ul className="space-y-1.5">
                    {debts.payables.map((supplier) => (
                      <li
                        key={supplier.supplier_id}
                        className="flex items-center justify-between gap-3 rounded-xl bg-amber-50/70 px-3 py-2 dark:bg-amber-500/[0.07]"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-xs font-semibold text-slate-900 dark:text-slate-50">
                            {supplier.name}
                          </p>
                          <p className="mt-0.5 truncate text-[10px] text-slate-500 dark:text-slate-400">
                            {supplier.phone ? `${supplier.phone} · ` : ""}
                            {supplier.purchases_count} {t("accountingPayablePurchasesUnit")}
                          </p>
                        </div>
                        <span className="shrink-0 text-xs font-semibold text-amber-900 tabular-nums dark:text-amber-200">
                          {formatUzs(supplier.outstanding)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[10px] leading-relaxed text-slate-500 dark:text-slate-400">
                  {t("accountingPayablesHint")}
                </p>
                <Link
                  to="/purchases"
                  className="inline-flex shrink-0 items-center gap-1 text-[11px] font-semibold text-emerald-700 underline-offset-2 hover:underline dark:text-emerald-300"
                >
                  {t("accountingGoToPurchases")}
                  <AppIcon name="arrowRight" className="h-3.5 w-3.5" />
                </Link>
              </div>
            </>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
