import type { Receipt } from "../../lib/api";
import { formatDateTime, formatQuantity } from "../../lib/format";
import { paymentMethodLabel, pricingModeLabel, t } from "../../lib/i18n";
import { formatUzs } from "../../lib/money";
import { cardClass, pillClass, secondaryButtonClass, warnPillClass } from "../../lib/ui";

function AmountRow({
  label,
  value,
  strong = false,
}: {
  label: string;
  value: string;
  strong?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between gap-2">
      <span className={strong ? "font-semibold text-slate-900 dark:text-slate-50" : "text-slate-600 dark:text-slate-300"}>{label}</span>
      <span className={strong ? "font-semibold text-slate-900 dark:text-slate-50" : "text-slate-800 dark:text-slate-200"}>{value}</span>
    </div>
  );
}

export function ReceiptView({ receipt }: { receipt: Receipt }) {
  return (
    <article className={`${cardClass} space-y-3`}>
      <header className="space-y-1 text-center">
        <p className="text-[11px] uppercase tracking-wide text-slate-400 dark:text-slate-400">{t("receiptTitle")}</p>
        <h3 className="text-base font-semibold text-slate-900 dark:text-slate-50">{receipt.shop.name}</h3>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {receipt.number} · {formatDateTime(receipt.created_at)}
        </p>
      </header>

      <div className="space-y-0.5 text-xs text-slate-600 dark:text-slate-300">
        <p>
          {t("receiptCustomer")}:{" "}
          {receipt.customer
            ? `${receipt.customer.name} · ${receipt.customer.phone}`
            : t("receiptRetailCustomer")}
        </p>
        {receipt.cashier ? (
          <p>
            {t("receiptCashier")}: {receipt.cashier}
          </p>
        ) : null}
      </div>

      <ul className="space-y-1.5 border-t border-dashed border-slate-200 dark:border-slate-800 pt-3">
        {receipt.items.map((item, index) => (
          <li key={`${item.product_name}-${index}`} className="text-xs">
            <div className="flex items-start justify-between gap-2">
              <span className="min-w-0 font-medium text-slate-900 dark:text-slate-50">{item.product_name}</span>
              <span className="shrink-0 font-semibold text-slate-900 dark:text-slate-50">
                {formatUzs(item.line_total)}
              </span>
            </div>
            {item.variant_color || item.pack_template_name ? (
              <p className="text-[10px] text-slate-500 dark:text-slate-400">
                {[item.variant_color, item.pack_template_name].filter(Boolean).join(" · ")}
              </p>
            ) : null}
            {item.composition?.length ? (
              <p className="text-[10px] text-slate-500 dark:text-slate-400">
                {item.composition.map((line) => `${line.size}: ${line.pairs}`).join(" · ")}
              </p>
            ) : null}
            <p className="text-slate-500 dark:text-slate-400">
              {formatQuantity(item.quantity)} {item.unit_name} × {formatUzs(item.unit_price)} ·{" "}
              {pricingModeLabel(item.pricing_mode)}
              {Number(item.discount_amount) > 0
                ? ` · −${formatUzs(item.discount_amount)}`
                : ""}
            </p>
          </li>
        ))}
      </ul>

      <div className="space-y-1 border-t border-dashed border-slate-200 dark:border-slate-800 pt-3 text-xs">
        <AmountRow label={t("receiptSubtotal")} value={formatUzs(receipt.subtotal)} />
        {Number(receipt.line_discount_amount) > 0 ? (
          <AmountRow
            label={t("receiptLineDiscount")}
            value={`−${formatUzs(receipt.line_discount_amount)}`}
          />
        ) : null}
        {Number(receipt.sale_discount_amount) > 0 ? (
          <AmountRow
            label={t("receiptSaleDiscount")}
            value={`−${formatUzs(receipt.sale_discount_amount)}`}
          />
        ) : null}
        <AmountRow label={t("receiptTotal")} value={formatUzs(receipt.total_amount)} strong />
        <AmountRow label={t("receiptPaid")} value={formatUzs(receipt.paid_amount)} />
        {Number(receipt.refunded_amount) > 0 ? (
          <AmountRow
            label={t("receiptRefunded")}
            value={formatUzs(receipt.refunded_amount)}
          />
        ) : null}
        {Number(receipt.outstanding) > 0 ? (
          <AmountRow
            label={t("receiptOutstanding")}
            value={formatUzs(receipt.outstanding)}
            strong
          />
        ) : null}
      </div>

      {receipt.payments.length > 0 ? (
        <div className="space-y-1 border-t border-dashed border-slate-200 dark:border-slate-800 pt-3 text-xs">
          <p className="font-semibold text-slate-700 dark:text-slate-200">{t("receiptPayments")}</p>
          {receipt.payments.map((payment) => (
            <p
              key={payment.id}
              className="flex items-center justify-between gap-2 text-slate-600 dark:text-slate-300"
            >
              <span>
                {paymentMethodLabel(payment.method)} · {formatDateTime(payment.paid_at)}
              </span>
              <span className="flex items-center gap-1.5">
                {payment.is_reversal ? (
                  <span className={warnPillClass}>{t("receiptReversal")}</span>
                ) : null}
                <span className="font-medium text-slate-900 dark:text-slate-50">{formatUzs(payment.amount)}</span>
              </span>
            </p>
          ))}
        </div>
      ) : null}

      {receipt.note ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {t("receiptNote")}: {receipt.note}
        </p>
      ) : null}

      <div className="flex items-center justify-between gap-2 border-t border-dashed border-slate-200 dark:border-slate-800 pt-3">
        <span className={pillClass}>{receipt.footer}</span>
        <button type="button" className={secondaryButtonClass} onClick={() => window.print()}>
          {t("receiptPrint")}
        </button>
      </div>
    </article>
  );
}
