import { useId, useState } from "react";

import { AppIcon } from "../../components/AppIcon";
import type { AnalyticsDaily } from "../../lib/api";
import { t } from "../../lib/i18n";
import { formatUzs } from "../../lib/money";
import { cardClass } from "../../lib/ui";
import { formatChartAxisDate, formatChartTooltipDate } from "./accounting-utils";

const MAX_CHART_DAYS = 14;

export function DailySalesChart({ daily }: { daily: AnalyticsDaily[] }) {
  const [hoveredDate, setHoveredDate] = useState<string | null>(null);
  const [pinnedDate, setPinnedDate] = useState<string | null>(null);
  const titleId = useId();
  const tooltipId = useId();
  const shown = daily.slice(-MAX_CHART_DAYS);

  if (shown.length === 0) {
    return (
      <section aria-labelledby={titleId} className={`${cardClass} space-y-2`}>
        <h2
          id={titleId}
          className="flex items-center gap-2 text-sm font-semibold tracking-tight text-slate-950 dark:text-slate-50"
        >
          <AppIcon name="report" className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
          {t("accountingDailyTitle")}
        </h2>
        <p className="rounded-2xl border border-dashed border-slate-200 px-3 py-7 text-center text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
          {t("accountingDailyEmpty")}
        </p>
      </section>
    );
  }

  const maxRevenue = Math.max(
    ...shown.map((day) => {
      const value = Number(day.revenue);
      return Number.isFinite(value) && value > 0 ? value : 0;
    }),
    0,
  );
  const activeDate = hoveredDate ?? pinnedDate;
  const activeDay = shown.find((day) => day.date === activeDate) ?? null;
  const periodLabel =
    shown.length === MAX_CHART_DAYS
      ? t("accountingDailyHint")
      : `${shown.length} ${t("accountingDailyDayCount")}`;
  const compactLabels = shown.length > 7;

  return (
    <section aria-labelledby={titleId} className={`${cardClass} space-y-3`}>
      <div className="flex items-center justify-between gap-2">
        <h2
          id={titleId}
          className="flex min-w-0 items-center gap-2 text-sm font-semibold tracking-tight text-slate-950 dark:text-slate-50"
        >
          <AppIcon name="report" className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
          <span className="truncate">{t("accountingDailyTitle")}</span>
        </h2>
        <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-medium text-slate-600 tabular-nums dark:bg-slate-800 dark:text-slate-300">
          {periodLabel}
        </span>
      </div>

      <div aria-live="polite" className="flex min-h-10 items-center">
        {activeDay ? (
          <div
            id={tooltipId}
            role="tooltip"
            className="inline-flex max-w-full flex-wrap items-center gap-x-2 gap-y-0.5 rounded-xl border border-emerald-200/80 bg-emerald-50 px-3 py-1.5 text-[10px] leading-snug text-emerald-950 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-100"
          >
            <span className="font-semibold tabular-nums">
              {formatChartTooltipDate(activeDay.date)}
            </span>
            <span
              aria-hidden="true"
              className="h-3 w-px bg-emerald-300/70 dark:bg-emerald-500/30"
            />
            <span className="font-semibold tabular-nums">{formatUzs(activeDay.revenue)}</span>
            <span className="text-emerald-800 tabular-nums dark:text-emerald-200">
              · {activeDay.sales_count} {t("accountingSalesUnit")}
            </span>
          </div>
        ) : (
          <p className="text-[10px] text-slate-500 dark:text-slate-400">
            {t("accountingDailyTooltipHint")}
          </p>
        )}
      </div>

      <div
        role="group"
        aria-label={t("accountingDailyTitle")}
        className="grid items-end gap-1"
        style={{ gridTemplateColumns: `repeat(${shown.length}, minmax(0, 1fr))` }}
      >
        {shown.map((day) => {
          const numericRevenue = Number(day.revenue);
          const safeRevenue =
            Number.isFinite(numericRevenue) && numericRevenue > 0 ? numericRevenue : 0;
          const barHeight =
            safeRevenue > 0 && maxRevenue > 0
              ? `${Math.max(8, Math.round((safeRevenue / maxRevenue) * 100))}%`
              : "2px";
          const isActive = activeDate === day.date;
          const isPinned = pinnedDate === day.date;

          return (
            <button
              key={day.date}
              type="button"
              aria-label={`${formatChartTooltipDate(day.date)}: ${formatUzs(day.revenue)}, ${day.sales_count} ${t("accountingSalesUnit")}`}
              aria-pressed={isPinned}
              aria-describedby={isActive ? tooltipId : undefined}
              onClick={() => {
                setPinnedDate((current) => (current === day.date ? null : day.date));
                setHoveredDate(null);
              }}
              onMouseEnter={() => setHoveredDate(day.date)}
              onMouseLeave={() => setHoveredDate(null)}
              onFocus={() => setHoveredDate(day.date)}
              onBlur={() => setHoveredDate(null)}
              className={`group flex min-w-0 flex-col items-center justify-end gap-1.5 rounded-xl px-0.5 pb-0.5 outline-none transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500/60 ${
                isPinned
                  ? "bg-emerald-50/80 dark:bg-emerald-500/10"
                  : "hover:bg-slate-50 dark:hover:bg-slate-800/40"
              }`}
            >
              <span className="flex h-[112px] w-full items-end justify-center">
                <span
                  aria-hidden="true"
                  className={`block w-full max-w-[26px] rounded-t-[7px] transition-[height,filter] duration-200 ${
                    safeRevenue > 0
                      ? `bg-linear-to-t from-emerald-700 to-emerald-400 dark:from-emerald-600 dark:to-emerald-300 ${
                          isActive ? "brightness-110 saturate-125" : ""
                        } ${pinnedDate && !isPinned && !isActive ? "opacity-55" : ""}`
                      : "bg-slate-300 dark:bg-slate-700"
                  }`}
                  style={{ height: barHeight }}
                />
              </span>
              <span
                aria-hidden="true"
                className={`block w-full whitespace-nowrap text-center text-[9px] leading-none tabular-nums ${
                  isActive
                    ? "font-semibold text-emerald-700 dark:text-emerald-300"
                    : "text-slate-500 dark:text-slate-400"
                }`}
              >
                {formatChartAxisDate(day.date, compactLabels)}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
