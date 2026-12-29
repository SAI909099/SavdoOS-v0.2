import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { AppIcon } from "../components/AppIcon";
import { CashflowOverview } from "../features/accounting/CashflowOverview";
import { DailySalesChart } from "../features/accounting/DailySalesChart";
import { DebtOverview } from "../features/accounting/DebtOverview";
import { PaymentBreakdown } from "../features/accounting/PaymentBreakdown";
import { PeriodControls } from "../features/accounting/PeriodControls";
import { ReportError, ReportSkeleton } from "../features/accounting/ReportFeedback";
import { SummaryHero } from "../features/accounting/SummaryHero";
import { TopProducts } from "../features/accounting/TopProducts";
import type { TopSort } from "../features/accounting/accounting-utils";
import {
  ApiError,
  downloadAnalyticsExcel,
  getAnalyticsSummary,
  listTopProducts,
  requireAccessToken,
} from "../lib/api";
import { t } from "../lib/i18n";
import { errorBannerClass, pageTitleClass } from "../lib/ui";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

function localIsoDate(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function datePresets() {
  const now = new Date();
  const today = localIsoDate(now);
  return {
    today,
    monthStart: localIsoDate(new Date(now.getFullYear(), now.getMonth(), 1)),
  };
}

export function AccountingPage() {
  const presets = datePresets();
  const [dateFrom, setDateFrom] = useState(presets.today);
  const [dateTo, setDateTo] = useState(presets.today);
  const [topSort, setTopSort] = useState<TopSort>("quantity");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const filters = { from: dateFrom || undefined, to: dateTo || undefined };

  const summaryQuery = useQuery({
    queryKey: ["analytics", "summary", dateFrom, dateTo],
    queryFn: ({ signal }) => getAnalyticsSummary(requireAccessToken(), filters, signal),
  });
  const topQuery = useQuery({
    queryKey: ["analytics", "top-products", dateFrom, dateTo, topSort],
    queryFn: ({ signal }) =>
      listTopProducts(
        requireAccessToken(),
        { ...filters, sort: topSort, limit: 10 },
        signal,
      ),
  });

  const summary = summaryQuery.data;
  const metrics = summary?.metrics;

  const handleExport = async () => {
    setExportError(null);
    setExporting(true);
    try {
      const { blob, filename } = await downloadAnalyticsExcel(
        requireAccessToken(),
        filters,
      );
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setExportError(errorText(error));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-4" aria-busy={summaryQuery.isFetching}>
      <header className="space-y-1">
        <div className="flex items-start justify-between gap-3">
          <h1 className={pageTitleClass}>{t("accountingTitle")}</h1>
          <button
            type="button"
            aria-label={t("accountingExport")}
            title={t("accountingExport")}
            className="tap-target inline-flex shrink-0 items-center gap-1.5 rounded-2xl border border-slate-200/80 bg-white px-3 py-2 text-[11px] font-semibold text-slate-700 shadow-[0_10px_30px_-24px_rgba(15,23,42,0.35)] transition hover:border-emerald-200 hover:bg-emerald-50 hover:text-emerald-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 disabled:opacity-60 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:border-emerald-500/40 dark:hover:bg-emerald-500/10 dark:hover:text-emerald-300"
            onClick={() => void handleExport()}
            disabled={exporting}
          >
            <AppIcon name="download" className="h-4 w-4" />
            <span>{exporting ? t("accountingExporting") : t("accountingExportShort")}</span>
          </button>
        </div>
        <p className="text-[10px] font-semibold leading-relaxed tracking-[0.025em] text-emerald-700 dark:text-emerald-300">
          {t("accountingSubtitle")}
        </p>
      </header>

      <PeriodControls
        dateFrom={dateFrom}
        dateTo={dateTo}
        today={presets.today}
        monthStart={presets.monthStart}
        onDateFromChange={setDateFrom}
        onDateToChange={setDateTo}
        onPreset={(from, to) => {
          setDateFrom(from);
          setDateTo(to);
        }}
      />

      {exportError ? (
        <p role="alert" className={errorBannerClass}>
          {exportError}
        </p>
      ) : null}

      {summaryQuery.isPending ? (
        <ReportSkeleton />
      ) : summaryQuery.isError ? (
        <ReportError
          message={errorText(summaryQuery.error)}
          onRetry={() => void summaryQuery.refetch()}
        />
      ) : metrics && summary ? (
        <>
          <SummaryHero metrics={metrics} />

          <CashflowOverview metrics={metrics} />

          <DebtOverview metrics={metrics} />

          {Number(metrics.cost_coverage_pct) < 100 ? (
            <p className="rounded-2xl bg-amber-50 px-3.5 py-2.5 text-[11px] leading-relaxed text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">
              {t("accountingCostWarning")}
            </p>
          ) : null}

          <PaymentBreakdown metrics={metrics} />

          <DailySalesChart daily={summary.daily} />

          <TopProducts
            products={topQuery.data ?? []}
            sort={topSort}
            onSort={setTopSort}
            isPending={topQuery.isPending}
            isError={topQuery.isError}
            errorMessage={topQuery.isError ? errorText(topQuery.error) : ""}
            onRetry={() => void topQuery.refetch()}
            stockValueCost={metrics.stock_value_cost}
            lowStockCount={metrics.low_stock_count}
          />

          <Link
            to="/sales"
            className="group flex items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white px-4 py-3 shadow-[0_10px_30px_-24px_rgba(15,23,42,0.35)] transition hover:border-emerald-200 hover:bg-emerald-50/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-emerald-500/30 dark:hover:bg-emerald-500/[0.06]"
          >
            <span className="min-w-0">
              <span className="block text-xs font-semibold tracking-tight text-slate-900 dark:text-slate-50">
                {t("accountingSalesLinkTitle")}
              </span>
              <span className="mt-0.5 block text-[10px] leading-snug text-slate-500 dark:text-slate-400">
                {t("accountingSalesLinkHint")}
              </span>
            </span>
            <span className="inline-flex shrink-0 items-center gap-1 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">
              {t("accountingSalesLinkAction")}
              <AppIcon
                name="arrowRight"
                className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5"
              />
            </span>
          </Link>
        </>
      ) : null}
    </div>
  );
}
