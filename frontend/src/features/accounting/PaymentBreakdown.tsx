import type { AnalyticsMetrics } from "../../lib/api";
import { t } from "../../lib/i18n";
import { formatUzs } from "../../lib/money";
import { cardClass } from "../../lib/ui";
import { paymentShares, type PaymentKey } from "./accounting-utils";

const paymentStyle: Record<
  PaymentKey,
  { dotClass: string; pillClass: string; barClass: string }
> = {
  cash: {
    dotClass: "bg-emerald-500 dark:bg-emerald-400",
    pillClass: "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300",
    barClass: "bg-emerald-500 dark:bg-emerald-400",
  },
  card: {
    dotClass: "bg-sky-500 dark:bg-sky-400",
    pillClass: "bg-sky-50 text-sky-700 dark:bg-sky-500/10 dark:text-sky-300",
    barClass: "bg-sky-500 dark:bg-sky-400",
  },
  debt: {
    dotClass: "bg-amber-500 dark:bg-amber-400",
    pillClass: "bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-200",
    barClass: "bg-amber-500 dark:bg-amber-400",
  },
};

export function PaymentBreakdown({ metrics }: { metrics: AnalyticsMetrics }) {
  const shares = paymentShares({
    cash: Number(metrics.cash_received),
    card: Number(metrics.card_received),
    debt: Number(metrics.receivables_current),
  });
  const rawAmounts: Record<PaymentKey, string> = {
    cash: metrics.cash_received,
    card: metrics.card_received,
    debt: metrics.receivables_current,
  };
  const paymentLabels: Record<PaymentKey, string> = {
    cash: t("accountingCash"),
    card: t("accountingCard"),
    debt: t("accountingReceivables"),
  };
  const barLabel = shares
    .map((share) => `${paymentLabels[share.key]} ${share.percent}%`)
    .join(", ");
  const refunds = Number(metrics.refunds);

  return (
    <section aria-label={t("accountingPaymentsTitle")} className={`${cardClass} space-y-4`}>
      <h2 className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">
        {t("accountingPaymentsTitle")}
      </h2>

      <div className="grid grid-cols-3 gap-3">
        {shares.map((share) => {
          const style = paymentStyle[share.key];
          return (
            <div key={share.key} className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className={`h-2 w-2 shrink-0 rounded-full ${style.dotClass}`}
                />
                <p className="truncate text-[11px] font-medium text-slate-500 dark:text-slate-400">
                  {paymentLabels[share.key]}
                </p>
              </div>
              <p className="mt-1.5 break-words text-[12px] font-semibold leading-tight text-slate-950 tabular-nums dark:text-slate-50">
                {formatUzs(rawAmounts[share.key])}
              </p>
              <span
                className={`mt-1.5 inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold tabular-nums ${style.pillClass}`}
              >
                {share.percent}%
              </span>
            </div>
          );
        })}
      </div>

      <div
        role="img"
        aria-label={barLabel}
        className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"
      >
        {shares.map((share) =>
          share.width > 0 ? (
            <span
              key={share.key}
              aria-hidden="true"
              className={`h-full ${paymentStyle[share.key].barClass}`}
              style={{ width: `${share.width}%` }}
            />
          ) : null,
        )}
      </div>

      <dl className="grid grid-cols-3 divide-x divide-slate-200 rounded-2xl bg-slate-50 px-3 py-2.5 dark:divide-slate-800 dark:bg-slate-950/50">
        <div className="min-w-0 pe-2">
          <dt className="text-[10px] font-medium leading-tight text-slate-500 dark:text-slate-400">
            {t("accountingAverageSale")}
          </dt>
          <dd className="mt-1 text-[11px] font-semibold leading-tight text-slate-950 tabular-nums dark:text-slate-50">
            {formatUzs(metrics.avg_sale_value)}
          </dd>
        </div>
        <div className="min-w-0 px-2">
          <dt className="text-[10px] font-medium leading-tight text-slate-500 dark:text-slate-400">
            {t("accountingCustomers")}
          </dt>
          <dd className="mt-1 text-[11px] font-semibold leading-tight text-slate-950 tabular-nums dark:text-slate-50">
            {metrics.customers_count} {t("accountingCustomersUnit")}
          </dd>
        </div>
        <div className="min-w-0 ps-2">
          <dt className="text-[10px] font-medium leading-tight text-slate-500 dark:text-slate-400">
            {t("accountingRefunds")}
          </dt>
          <dd
            className={`mt-1 text-[11px] font-semibold leading-tight tabular-nums ${
              refunds > 0
                ? "text-rose-700 dark:text-rose-300"
                : "text-slate-600 dark:text-slate-400"
            }`}
          >
            {refunds > 0 ? formatUzs(metrics.refunds) : t("accountingNoRefunds")}
          </dd>
        </div>
      </dl>
    </section>
  );
}
