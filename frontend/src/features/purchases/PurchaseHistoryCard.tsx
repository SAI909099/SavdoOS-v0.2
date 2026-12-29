import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { NumericInput } from "../../components/NumericInput";
import {
  ApiError,
  addPurchasePayment,
  requireAccessToken,
  type Purchase,
  type PurchasePaymentMethod,
} from "../../lib/api";
import { formatDateTime, formatQuantity } from "../../lib/format";
import { newOperationId } from "../../lib/ids";
import { paymentMethodLabel, t } from "../../lib/i18n";
import { formatUzs } from "../../lib/money";
import {
  cardClass,
  errorBannerClass,
  inputClass,
  labelClass,
  pillClass,
  primaryButtonClass,
  secondaryButtonClass,
  selectClass,
  successPillClass,
} from "../../lib/ui";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

export function PurchaseHistoryCard({ purchase }: { purchase: Purchase }) {
  const queryClient = useQueryClient();
  const [showPayment, setShowPayment] = useState(false);
  const [paymentAmount, setPaymentAmount] = useState("0");
  const [paymentMethod, setPaymentMethod] =
    useState<PurchasePaymentMethod>("cash");
  const [operationId, setOperationId] = useState<string | null>(null);
  const hasOutstanding = Number(purchase.outstanding) > 0;

  const paymentMutation = useMutation({
    mutationFn: (nextOperationId: string) =>
      addPurchasePayment(requireAccessToken(), purchase.id, nextOperationId, {
        operation_id: nextOperationId,
        amount: paymentAmount.trim(),
        method: paymentMethod,
      }),
    onSuccess: () => {
      setShowPayment(false);
      setPaymentAmount("0");
      setOperationId(null);
      void queryClient.invalidateQueries({ queryKey: ["purchases"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
    },
  });

  const openPaymentForm = () => {
    setPaymentAmount(purchase.outstanding);
    setPaymentMethod("cash");
    setOperationId(newOperationId());
    paymentMutation.reset();
    setShowPayment(true);
  };

  const handlePayment = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextOperationId = operationId ?? newOperationId();
    setOperationId(nextOperationId);
    paymentMutation.mutate(nextOperationId);
  };

  return (
    <article className={`${cardClass} space-y-2`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-slate-900 dark:text-slate-50">
            {t("purchasesNumber")}: {purchase.number}
          </p>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            {formatDateTime(purchase.created_at)} ·{" "}
            {purchase.supplier_name ?? t("purchasesSupplierNone")}
          </p>
        </div>
        <span className="shrink-0 text-sm font-semibold text-slate-900 dark:text-slate-50">
          {formatUzs(purchase.total_amount)}
        </span>
      </div>

      <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-slate-600 dark:text-slate-300">
        <span>
          {t("purchasesPaid")}: {formatUzs(purchase.paid_amount)}
        </span>
        {hasOutstanding ? (
          <span className="font-medium text-amber-800 dark:text-amber-200">
            {t("purchasesOutstanding")}: {formatUzs(purchase.outstanding)}
          </span>
        ) : null}
      </div>

      <ul className="space-y-1 rounded-xl bg-slate-50 dark:bg-slate-900/60 p-3 text-xs text-slate-700 dark:text-slate-200">
        {purchase.items.map((item) => (
          <li key={item.id} className="flex items-start justify-between gap-2">
            <span className="min-w-0">
              <span className="block truncate">
                {item.product_name}
                {item.variant?.color ? ` · ${item.variant.color}` : ""}
                {item.pack_template?.name ? ` · ${item.pack_template.name}` : ""}
                {" · "}{formatQuantity(item.quantity)} {t("unitPack")} ×{" "}
                {formatUzs(item.unit_cost)}
              </span>
              <span className="mt-0.5 block text-[10px] text-slate-500 dark:text-slate-400">
                {item.composition_snapshot?.length
                  ? item.composition_snapshot.map((line) => `${line.size}: ${line.pairs}`).join(" · ")
                  : `${t("purchasesPackContains")}: ${item.pack_size} ${t("unitPiece")}`}
              </span>
            </span>
            <span className="shrink-0 font-medium text-slate-900 dark:text-slate-50">
              {formatUzs(item.line_total)}
            </span>
          </li>
        ))}
      </ul>

      {purchase.payments.length > 0 ? (
        <div className="space-y-1 text-[11px] text-slate-500 dark:text-slate-400">
          <p className="font-medium text-slate-600 dark:text-slate-300">
            {t("purchasesPaymentsTitle")}
          </p>
          <ul className="space-y-0.5">
            {purchase.payments.map((payment) => (
              <li key={payment.id} className="flex items-center justify-between gap-2">
                <span className="min-w-0 truncate">
                  {paymentMethodLabel(payment.method)} · {formatDateTime(payment.paid_at)}
                </span>
                <span className="shrink-0 tabular-nums">{formatUzs(payment.amount)}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <span className={purchase.cost_updated ? successPillClass : pillClass}>
          {purchase.cost_updated
            ? t("purchasesCostUpdated")
            : t("purchasesCostNotUpdated")}
        </span>
        {!hasOutstanding ? (
          <span className={successPillClass}>{t("purchasesPaidInFull")}</span>
        ) : null}
        {purchase.note ? (
          <span className="text-xs text-slate-500 dark:text-slate-400">{purchase.note}</span>
        ) : null}
      </div>

      {hasOutstanding && !showPayment ? (
        <button type="button" className={secondaryButtonClass} onClick={openPaymentForm}>
          {t("purchasesPay")}
        </button>
      ) : null}

      {hasOutstanding && showPayment ? (
        <form className="space-y-2 rounded-xl bg-slate-50 dark:bg-slate-900/60 p-3" onSubmit={handlePayment}>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className={labelClass} htmlFor={`purchase-payment-amount-${purchase.id}`}>
                {t("purchasesPaymentAmount")}
              </label>
              <NumericInput
                id={`purchase-payment-amount-${purchase.id}`}
                className={inputClass}
                value={paymentAmount}
                onValueChange={setPaymentAmount}
                kind="decimal"
                inputMode="decimal"
                required
              />
            </div>
            <div>
              <label className={labelClass} htmlFor={`purchase-payment-method-${purchase.id}`}>
                {t("posPaymentMethod")}
              </label>
              <select
                id={`purchase-payment-method-${purchase.id}`}
                className={selectClass}
                value={paymentMethod}
                onChange={(event) =>
                  setPaymentMethod(event.target.value as PurchasePaymentMethod)
                }
              >
                {(["cash", "card", "transfer"] as PurchasePaymentMethod[]).map((method) => (
                  <option key={method} value={method}>
                    {paymentMethodLabel(method)}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {paymentMutation.isError ? (
            <p className={errorBannerClass}>{errorText(paymentMutation.error)}</p>
          ) : null}
          <div className="flex gap-2">
            <button
              type="submit"
              className={primaryButtonClass}
              disabled={paymentMutation.isPending}
            >
              {paymentMutation.isPending
                ? t("commonSaving")
                : t("purchasesPaymentSubmit")}
            </button>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => setShowPayment(false)}
              disabled={paymentMutation.isPending}
            >
              {t("commonCancel")}
            </button>
          </div>
        </form>
      ) : null}
    </article>
  );
}
