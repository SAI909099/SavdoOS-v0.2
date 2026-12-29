import { AppIcon } from "../../components/AppIcon";
import type { AnalyticsTopProduct } from "../../lib/api";
import { formatQuantity } from "../../lib/format";
import { t } from "../../lib/i18n";
import { formatUzs } from "../../lib/money";
import { cardClass } from "../../lib/ui";
import type { TopSort } from "./accounting-utils";
import { ReportError } from "./ReportFeedback";

export interface TopProductsProps {
  products: AnalyticsTopProduct[];
  sort: TopSort;
  onSort: (sort: TopSort) => void;
  isPending: boolean;
  isError: boolean;
  errorMessage: string;
  onRetry: () => void;
  stockValueCost: string;
  lowStockCount: number;
}

const loadingRows = ["one", "two", "three"];

export function TopProducts({
  products,
  sort,
  onSort,
  isPending,
  isError,
  errorMessage,
  onRetry,
  stockValueCost,
  lowStockCount,
}: TopProductsProps) {
  const stockSummary = `${t("accountingStockSummaryPrefix")}: ${formatUzs(stockValueCost)}${
    lowStockCount > 0 ? ` | ${lowStockCount} ${t("accountingLowStockRemaining")}` : ""
  }`;

  return (
    <section aria-label={t("accountingTopTitle")} className={`${cardClass} space-y-3`}>
      <h2 className="flex items-center gap-2 text-sm font-semibold tracking-tight text-slate-950 dark:text-slate-50">
        <AppIcon name="trendUp" className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
        <span className="min-w-0">{t("accountingTopTitle")}</span>
      </h2>

      <p
        className={`flex items-start gap-1.5 rounded-2xl px-3 py-2 text-[10px] font-medium leading-snug tabular-nums ${
          lowStockCount > 0
            ? "bg-amber-50 text-amber-900 dark:bg-amber-500/10 dark:text-amber-200"
            : "bg-emerald-50/80 text-emerald-800 dark:bg-emerald-500/[0.07] dark:text-emerald-200"
        }`}
      >
        <AppIcon name="inventory" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
        <span className="min-w-0">{stockSummary}</span>
      </p>

      <div className="grid grid-cols-2 gap-1 rounded-xl bg-slate-100 p-1 text-[11px] dark:bg-slate-800/80">
        {(
          [
            ["quantity", t("accountingTopByQuantity")],
            ["revenue", t("accountingTopByRevenue")],
          ] as Array<[TopSort, string]>
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={sort === value}
            onClick={() => onSort(value)}
            className={`tap-target min-w-0 rounded-lg px-2 py-1.5 font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 ${
              sort === value
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-50"
                : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {isPending ? (
        <div role="status" className="space-y-2">
          <span className="sr-only">{t("commonLoading")}</span>
          {loadingRows.map((row) => (
            <div
              key={row}
              className="flex items-center gap-3 rounded-2xl bg-slate-50 px-3 py-3 motion-safe:animate-pulse dark:bg-slate-950/45"
            >
              <div className="h-6 w-6 shrink-0 rounded-lg bg-slate-200 dark:bg-slate-800" />
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="h-3 w-1/2 rounded-full bg-slate-200 dark:bg-slate-800" />
                <div className="h-2 w-3/4 rounded-full bg-slate-200 dark:bg-slate-800" />
              </div>
              <div className="h-3 w-16 shrink-0 rounded-full bg-slate-200 dark:bg-slate-800" />
            </div>
          ))}
        </div>
      ) : isError ? (
        <ReportError message={errorMessage} onRetry={onRetry} />
      ) : products.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-slate-200 px-3 py-7 text-center text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
          {t("accountingTopEmpty")}
        </p>
      ) : (
        <ol className="space-y-2">
          {products.map((product, index) => {
            const profit = Number(product.gross_profit);
            return (
              <li
                key={product.product_id}
                className="rounded-2xl bg-slate-50 px-2.5 py-2.5 dark:bg-slate-950/45"
              >
                <div className="flex items-start gap-2.5">
                  <span
                    className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-lg text-[10px] font-bold tabular-nums ${
                      index === 0
                        ? "bg-emerald-700 text-white dark:bg-emerald-500 dark:text-slate-950"
                        : "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300"
                    }`}
                  >
                    {index + 1}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p
                      title={product.product_name}
                      className="truncate text-[13px] font-semibold leading-tight tracking-tight text-slate-950 dark:text-slate-50"
                    >
                      {product.product_name}
                    </p>
                    <p className="mt-1 text-[10px] leading-snug text-slate-600 tabular-nums dark:text-slate-400">
                      {formatQuantity(product.quantity_sold)} {t("unitPack")} · {product.sales_count}{" "}
                      {t("accountingSalesUnit")}
                    </p>
                    {product.pairs_sold !== undefined ? (
                      <p className="text-[10px] leading-snug text-slate-500 tabular-nums dark:text-slate-500">
                        {formatQuantity(product.pairs_sold)} {t("accountingPairsSold")}
                      </p>
                    ) : null}
                  </div>
                  <div className="min-w-0 max-w-[48%] shrink-0 text-right">
                    <p className="break-words text-[12px] font-semibold leading-tight text-slate-950 tabular-nums dark:text-slate-50">
                      {formatUzs(product.revenue)}
                    </p>
                    <p
                      className={`mt-1 break-words text-[10px] leading-snug tabular-nums ${
                        Number.isFinite(profit) && profit < 0
                          ? "text-amber-700 dark:text-amber-300"
                          : "text-emerald-700 dark:text-emerald-300"
                      }`}
                    >
                      {t("accountingTopProfit")}: {formatUzs(product.gross_profit)}
                    </p>
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
