import type { AnalyticsMetrics } from "../../lib/api";
import { t } from "../../lib/i18n";
import { formatUzs } from "../../lib/money";
import { cardClass } from "../../lib/ui";

export function CashflowOverview({ metrics }: { metrics: AnalyticsMetrics }) {
  const net = Number(metrics.net_cashflow);

  return (
    <section aria-label={t("accountingCashflowTitle")} className={`${cardClass} space-y-3`}>
      <div>
        <h2 className="text-sm font-semibold tracking-tight text-slate-900 dark:text-slate-50">
          {t("accountingCashflowTitle")}
        </h2>
        <p className="mt-1 text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">
          {t("accountingCashflowHint")}
        </p>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="min-w-0 rounded-2xl bg-emerald-50 p-3 dark:bg-emerald-500/10">
          <p className="text-[10px] font-medium leading-tight text-emerald-800 dark:text-emerald-300">
            {t("accountingCashIn")}
          </p>
          <p className="mt-1.5 break-words text-sm font-semibold leading-tight text-emerald-950 tabular-nums dark:text-emerald-100">
            {formatUzs(metrics.cash_in_total)}
          </p>
          <p className="mt-1 text-[10px] leading-snug text-emerald-800/80 dark:text-emerald-200/80">
            {t("accountingCashInHint")}
          </p>
        </div>
        <div className="min-w-0 rounded-2xl bg-rose-50 p-3 dark:bg-rose-500/10">
          <p className="text-[10px] font-medium leading-tight text-rose-800 dark:text-rose-300">
            {t("accountingCashOut")}
          </p>
          <p className="mt-1.5 break-words text-sm font-semibold leading-tight text-rose-950 tabular-nums dark:text-rose-100">
            {formatUzs(metrics.supplier_paid_total)}
          </p>
          <p className="mt-1 text-[10px] leading-snug text-rose-800/80 dark:text-rose-200/80">
            {t("accountingCashOutHint")}
          </p>
        </div>
      </div>

      <div className="flex items-center justify-between gap-3 rounded-2xl bg-slate-50 px-3 py-2.5 dark:bg-slate-950/50">
        <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
          {t("accountingNetCashflow")}
        </span>
        <span
          className={`shrink-0 text-sm font-semibold tabular-nums ${
            net >= 0
              ? "text-emerald-800 dark:text-emerald-300"
              : "text-rose-700 dark:text-rose-300"
          }`}
        >
          {formatUzs(metrics.net_cashflow)}
        </span>
      </div>
    </section>
  );
}
