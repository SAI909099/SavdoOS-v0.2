import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";

import { NumericInput } from "../../components/NumericInput";
import {
  ApiError,
  addSalePayment,
  listCustomerSales,
  requireAccessToken,
  type Debtor,
  type PaymentMethod,
} from "../../lib/api";
import { formatDateTime } from "../../lib/format";
import { t } from "../../lib/i18n";
import { newOperationId } from "../../lib/ids";
import { formatUzs } from "../../lib/money";
import { formatCents, parseMoneyToCents } from "../../lib/sale-math";
import {
  errorBannerClass,
  inputClass,
  labelClass,
  primaryButtonClass,
  secondaryButtonClass,
  selectClass,
} from "../../lib/ui";

const PAYMENT_METHODS: PaymentMethod[] = ["cash", "card"];

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

interface PaymentAttempt {
  snapshot: string;
  operationId: string;
}

export function CustomerDebtPaymentPanel({
  debtor,
  onClose,
}: {
  debtor: Debtor;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [selectedSaleId, setSelectedSaleId] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("cash");
  const [paymentAmount, setPaymentAmount] = useState("");
  const [amountTouched, setAmountTouched] = useState(false);
  const [paymentError, setPaymentError] = useState<string | null>(null);
  const [paymentReceived, setPaymentReceived] = useState(false);
  const attempt = useRef<PaymentAttempt | null>(null);

  const salesQuery = useQuery({
    queryKey: ["customer-sales", debtor.customer_id],
    queryFn: ({ signal }) =>
      listCustomerSales(
        requireAccessToken(),
        debtor.customer_id,
        { limit: 100 },
        signal,
      ),
  });

  const unpaidSales = (salesQuery.data?.items ?? []).filter(
    (sale) => Number(sale.outstanding) > 0,
  );
  const selectedSale =
    unpaidSales.find((sale) => sale.id === selectedSaleId) ?? unpaidSales[0] ?? null;
  const amountValue =
    amountTouched || !selectedSale ? paymentAmount : selectedSale.outstanding;

  const paymentMutation = useMutation({
    mutationFn: (input: {
      saleId: string;
      operationId: string;
      method: PaymentMethod;
      amount: string;
    }) =>
      addSalePayment(requireAccessToken(), input.saleId, input.operationId, {
        operation_id: input.operationId,
        method: input.method,
        amount: input.amount,
      }),
    onSuccess: () => {
      attempt.current = null;
      setPaymentAmount("");
      setAmountTouched(false);
      setPaymentError(null);
      setPaymentReceived(true);
      for (const key of [
        "analytics",
        "sales",
        "sale",
        "payments",
        "customers",
        "customer-balance",
        "debtors",
        "customer-sales",
        "customer-payments",
      ]) {
        void queryClient.invalidateQueries({ queryKey: [key] });
      }
    },
    onError: (error) => {
      setPaymentReceived(false);
      setPaymentError(errorText(error));
    },
  });

  const selectSale = (saleId: string) => {
    setSelectedSaleId(saleId);
    setPaymentAmount("");
    setAmountTouched(false);
    setPaymentError(null);
    setPaymentReceived(false);
    attempt.current = null;
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedSale) return;
    setPaymentError(null);
    setPaymentReceived(false);
    const cents = parseMoneyToCents(amountValue.trim());
    if (cents === null || cents <= 0n) {
      setPaymentError(t("posErrPaymentInvalid"));
      return;
    }
    const snapshot = `${selectedSale.id}|${paymentMethod}|${formatCents(cents)}`;
    if (attempt.current?.snapshot !== snapshot) {
      attempt.current = { snapshot, operationId: newOperationId() };
    }
    paymentMutation.mutate({
      saleId: selectedSale.id,
      operationId: attempt.current.operationId,
      method: paymentMethod,
      amount: formatCents(cents),
    });
  };

  return (
    <div className="space-y-2 rounded-2xl border border-emerald-200/80 bg-white p-3 dark:border-emerald-500/20 dark:bg-slate-950/40">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-xs font-semibold text-slate-900 dark:text-slate-50">
            {debtor.name}
          </p>
          {debtor.phone ? (
            <p className="mt-0.5 truncate text-[10px] text-slate-500 dark:text-slate-400">
              {debtor.phone}
            </p>
          ) : null}
        </div>
        <button type="button" className={secondaryButtonClass} onClick={onClose}>
          {t("commonClose")}
        </button>
      </div>

      {paymentReceived ? (
        <p
          role="status"
          className="rounded-xl bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-200"
        >
          {t("accountingPaymentReceived")}
        </p>
      ) : null}

      {salesQuery.isPending ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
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
      ) : unpaidSales.length === 0 || !selectedSale ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {t("accountingNoUnpaidSales")}
        </p>
      ) : (
        <form className="space-y-2" onSubmit={handleSubmit}>
          <div>
            <label
              className={labelClass}
              htmlFor={`debt-payment-sale-${debtor.customer_id}`}
            >
              {t("accountingUnpaidSales")}
            </label>
            <select
              id={`debt-payment-sale-${debtor.customer_id}`}
              className={selectClass}
              value={selectedSale.id}
              onChange={(event) => selectSale(event.target.value)}
            >
              {unpaidSales.map((sale) => (
                <option key={sale.id} value={sale.id}>
                  {sale.number} · {formatUzs(sale.outstanding)}
                </option>
              ))}
            </select>
          </div>
          <p className="flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-500 dark:text-slate-400">
            <span>{formatDateTime(selectedSale.created_at)}</span>
            <span>
              {t("salesTotal")}: {formatUzs(selectedSale.total_amount)}
            </span>
            <span className="font-medium text-amber-800 dark:text-amber-200">
              {t("salesOutstanding")}: {formatUzs(selectedSale.outstanding)}
            </span>
          </p>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label
                className={labelClass}
                htmlFor={`debt-payment-method-${debtor.customer_id}`}
              >
                {t("posPaymentMethod")}
              </label>
              <select
                id={`debt-payment-method-${debtor.customer_id}`}
                className={selectClass}
                value={paymentMethod}
                onChange={(event) =>
                  setPaymentMethod(event.target.value as PaymentMethod)
                }
              >
                {PAYMENT_METHODS.map((method) => (
                  <option key={method} value={method}>
                    {t(method === "card" ? "paymentCard" : "paymentCash")}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label
                className={labelClass}
                htmlFor={`debt-payment-amount-${debtor.customer_id}`}
              >
                {t("posPaymentAmount")}
              </label>
              <NumericInput
                id={`debt-payment-amount-${debtor.customer_id}`}
                className={inputClass}
                value={amountValue}
                onValueChange={(value) => {
                  setAmountTouched(true);
                  setPaymentAmount(value);
                  setPaymentError(null);
                  setPaymentReceived(false);
                }}
                kind="decimal"
                inputMode="decimal"
                required
              />
            </div>
          </div>
          {paymentError ? <p className={errorBannerClass}>{paymentError}</p> : null}
          <button
            type="submit"
            className={primaryButtonClass}
            disabled={paymentMutation.isPending || !amountValue.trim()}
          >
            {paymentMutation.isPending ? t("commonSaving") : t("accountingCollectSubmit")}
          </button>
        </form>
      )}
    </div>
  );
}
