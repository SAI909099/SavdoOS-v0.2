import type { AnalyticsMetrics } from "../../lib/api";
import { formatQuantity } from "../../lib/format";
import { t } from "../../lib/i18n";
import { formatUzs } from "../../lib/money";
import { clampPercent } from "./accounting-utils";

export function SummaryHero({ metrics }: { metrics: AnalyticsMetrics }) {
  const coverage = clampPercent(metrics.cost_coverage_pct);
  const coverageLabel = formatQuantity(metrics.cost_coverage_pct);

  return (
    <section
      aria-label={t("accountingRevenue")}
      className="relative overflow-hidden rounded-[26px] border border-emerald-300/15 bg-[linear-gradient(135deg,#052e22_0%,#064e3b_44%,#047857_100%)] p-4 text-white shadow-[0_26px_55px_-30px_rgba(5,150,105,0.8)] min-[380px]:p-5"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-14 -top-16 h-44 w-44 rounded-full border border-emerald-200/10 bg-emerald-300/15 blur-2xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-24 -left-16 h-44 w-44 rounded-full bg-teal-300/10 blur-2xl"
      />

      <div className="relative">
        <div className="flex items-start justify-between gap-3">
          <p className="pt-1 text-[11px] font-medium tracking-wide text-emerald-50/90">
            {t("accountingRevenue")}
          </p>
          <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-2.5 py-1 text-[10px] font-semibold text-emerald-50 tabular-nums backdrop-blur-sm">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-emerald-300" />
            {metrics.sales_count} {t("accountingSalesUnit")}
          </span>
        </div>

        <p className="mt-2 text-[clamp(1.8rem,9vw,2.2rem)] font-semibold leading-[1.05] tracking-[-0.04em] text-white tabular-nums">
          {formatUzs(metrics.revenue_net)}
        </p>
        <p className="mt-2 text-[11px] leading-relaxed text-emerald-50/90">
          {t("accountingRevenueHint")}
        </p>

        <div className="mt-5 grid grid-cols-3 divide-x divide-white/10 rounded-2xl border border-white/10 bg-emerald-950/30 px-2.5 py-3 backdrop-blur-[2px] min-[380px]:px-3">
          <div className="min-w-0 pe-1.5 min-[380px]:pe-2.5">
            <p className="text-[10px] font-medium leading-tight text-emerald-50/90">
              {t("accountingGrossProfit")}
            </p>
            <p className="mt-1.5 break-words text-[11px] font-semibold leading-tight text-white tabular-nums">
              {formatUzs(metrics.gross_profit)}
            </p>
          </div>
          <div className="min-w-0 px-1.5 min-[380px]:px-2.5">
            <p className="text-[10px] font-medium leading-tight text-emerald-50/90">
              {t("accountingCogs")}
            </p>
            <p className="mt-1.5 break-words text-[11px] font-semibold leading-tight text-white tabular-nums">
              {formatUzs(metrics.cogs)}
            </p>
          </div>
          <div className="min-w-0 ps-1.5 min-[380px]:ps-2.5">
            <p className="text-[10px] font-medium leading-tight text-emerald-50/90">
              {t("accountingCostCoverage")}
            </p>
            <p className="mt-1.5 text-[11px] font-semibold leading-tight text-white tabular-nums">
              {coverageLabel}%
            </p>
            <div
              role="progressbar"
              aria-label={t("accountingCostCoverage")}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={coverage}
              className="mt-2 h-1 overflow-hidden rounded-full bg-white/10"
            >
              <div
                className="h-full rounded-full bg-emerald-300 transition-[width] duration-200"
                style={{ width: `${coverage}%` }}
              />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
