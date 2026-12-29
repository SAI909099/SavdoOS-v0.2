import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { AppIcon } from "../components/AppIcon";
import {
  ApiError,
  createCustomer,
  getCustomerBotLink,
  listCustomerBotEvents,
  listCustomers,
  requireAccessToken,
} from "../lib/api";
import { formatDateTime } from "../lib/format";
import { botEventKindLabel, botEventStatusLabel, t } from "../lib/i18n";
import {
  cardClass,
  errorBannerClass,
  inputClass,
  labelClass,
  pageTitleClass,
  pillClass,
  primaryButtonClass,
  secondaryButtonClass,
  successPillClass,
  warnPillClass,
} from "../lib/ui";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : t("errorGeneric");
}

export function CustomersPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const query = deferredSearch.trim();
  const [showArchived, setShowArchived] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [showBotEvents, setShowBotEvents] = useState(false);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [note, setNote] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const customersQuery = useQuery({
    queryKey: ["customers", query, showArchived],
    queryFn: ({ signal }) =>
      listCustomers(
        requireAccessToken(),
        {
          q: query || undefined,
          include_archived: showArchived || undefined,
          limit: 100,
        },
        signal,
      ),
    refetchInterval: 10_000,
  });

  const botLinkQuery = useQuery({
    queryKey: ["customer-bot-link"],
    queryFn: ({ signal }) => getCustomerBotLink(requireAccessToken(), signal),
    refetchInterval: 30_000,
  });

  const botEventsQuery = useQuery({
    queryKey: ["customer-bot-events"],
    queryFn: ({ signal }) => listCustomerBotEvents(requireAccessToken(), 10, signal),
    enabled: showBotEvents,
    refetchInterval: 10_000,
  });

  const copyBotLink = async () => {
    const url = botLinkQuery.data?.url;
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  const createMutation = useMutation({
    mutationFn: () =>
      createCustomer(requireAccessToken(), {
        name: name.trim(),
        phone: phone.trim(),
        note: note.trim() || undefined,
      }),
    onSuccess: () => {
      setName("");
      setPhone("");
      setNote("");
      setFormError(null);
      setShowForm(false);
      void queryClient.invalidateQueries({ queryKey: ["customers"] });
    },
    onError: (error) => setFormError(errorText(error)),
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    if (!name.trim()) {
      setFormError(t("customersCreateErrorName"));
      return;
    }
    if (!phone.trim()) {
      setFormError(t("customersCreateErrorPhone"));
      return;
    }
    createMutation.mutate();
  };

  const customers = customersQuery.data?.items ?? [];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h1 className={pageTitleClass}>{t("customersTitle")}</h1>
        <button
          type="button"
          className={secondaryButtonClass}
          onClick={() => {
            setShowForm((value) => !value);
            setFormError(null);
          }}
        >
          {t("customersAdd")}
        </button>
      </div>

      <section className={`${cardClass} space-y-3`}>
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">
              {t("customersTelegramTitle")}
            </h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              {t("customersTelegramHint")}
            </p>
          </div>
          <span className={botLinkQuery.data?.configured ? successPillClass : warnPillClass}>
            {botLinkQuery.data?.configured
              ? `@${botLinkQuery.data.username ?? "bot"}`
              : t("customersTelegramNotConfigured")}
          </span>
        </div>

        {botLinkQuery.data?.url ? (
          <div className="space-y-2">
            <label className={labelClass} htmlFor="customer-bot-link">
              {t("customersTelegramLinkLabel")}
            </label>
            <div className="flex gap-2">
              <input
                id="customer-bot-link"
                className={`${inputClass} min-w-0 flex-1 text-xs`}
                value={botLinkQuery.data.url}
                readOnly
                onFocus={(event) => event.currentTarget.select()}
              />
              <button
                type="button"
                className={`${secondaryButtonClass} shrink-0`}
                onClick={() => void copyBotLink()}
              >
                {copied ? t("customersTelegramCopied") : t("customersTelegramCopy")}
              </button>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {t("customersTelegramLinkedCount")}:{" "}
              <span className="font-semibold text-slate-800 dark:text-slate-100">
                {botLinkQuery.data.linked_customers}
              </span>
            </p>
          </div>
        ) : botLinkQuery.isError ? (
          <p className={errorBannerClass}>{errorText(botLinkQuery.error)}</p>
        ) : botLinkQuery.data?.configured && !botLinkQuery.data.username ? (
          <p className="text-xs text-amber-700 dark:text-amber-300">
            {t("customersTelegramNoUsername")}
          </p>
        ) : null}

        <div className="border-t border-slate-200 pt-1 dark:border-slate-800">
          <h3 className="text-xs font-semibold text-slate-700 dark:text-slate-200">
            <button
              type="button"
              aria-expanded={showBotEvents}
              aria-controls="customer-bot-events"
              className="tap-target flex w-full items-center justify-between gap-2 rounded-xl px-1 py-2 text-left font-semibold text-slate-700 transition-colors hover:text-emerald-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 dark:text-slate-200 dark:hover:text-emerald-300"
              onClick={() => setShowBotEvents((open) => !open)}
            >
              <span className="flex items-center gap-2">
                <AppIcon
                  name="receipt"
                  className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400"
                />
                {t("customersTelegramEventsTitle")}
              </span>
              <AppIcon
                name="chevronDown"
                className={`h-4 w-4 shrink-0 text-slate-500 transition-transform dark:text-slate-400 ${
                  showBotEvents ? "rotate-180" : ""
                }`}
              />
            </button>
          </h3>

          <div id="customer-bot-events" hidden={!showBotEvents} className="space-y-2 pb-1 pt-1">
            {showBotEvents ? (
              botEventsQuery.isPending ? (
                <p
                  role="status"
                  className="py-3 text-center text-xs text-slate-500 dark:text-slate-400"
                >
                  {t("commonLoading")}
                </p>
              ) : botEventsQuery.isError ? (
                <div
                  role="alert"
                  className={`${errorBannerClass} flex flex-wrap items-center justify-between gap-2`}
                >
                  <p className="min-w-0 flex-1">{errorText(botEventsQuery.error)}</p>
                  <button
                    type="button"
                    className={secondaryButtonClass}
                    disabled={botEventsQuery.isFetching}
                    onClick={() => void botEventsQuery.refetch()}
                  >
                    {t("retry")}
                  </button>
                </div>
              ) : (botEventsQuery.data ?? []).length === 0 ? (
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {t("customersTelegramEventsEmpty")}
                </p>
              ) : (
                <ul className="space-y-2">
                  {(botEventsQuery.data ?? []).map((event) => (
                    <li
                      key={event.id}
                      className="rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-950/50"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-900 dark:text-slate-50">
                          {botEventKindLabel(event.kind)}
                          {event.sale_number ? ` · ${event.sale_number}` : ""}
                        </span>
                        <span
                          className={
                            event.status === "failed" ? warnPillClass : successPillClass
                          }
                        >
                          {botEventStatusLabel(event.status)}
                        </span>
                      </div>
                      <p className="mt-1 truncate text-xs text-slate-600 dark:text-slate-300">
                        {event.customer_name ?? event.telegram_name}
                        {event.telegram_username ? ` (@${event.telegram_username})` : ""}
                      </p>
                      {event.error ? (
                        <p className="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                          {event.error}
                        </p>
                      ) : null}
                      <p className="mt-0.5 text-[11px] text-slate-400">
                        {formatDateTime(event.created_at)}
                      </p>
                    </li>
                  ))}
                </ul>
              )
            ) : null}
          </div>
        </div>
      </section>

      {showForm ? (
        <form className={`${cardClass} space-y-3`} onSubmit={handleSubmit}>
          <div>
            <label className={labelClass} htmlFor="customer-name">
              {t("customersName")}
            </label>
            <input
              id="customer-name"
              className={inputClass}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="customer-phone">
              {t("customersPhone")}
            </label>
            <input
              id="customer-phone"
              className={inputClass}
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
              inputMode="tel"
              placeholder="+998 90 123 45 67"
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="customer-note">
              {t("customersNote")}
            </label>
            <input
              id="customer-note"
              className={inputClass}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </div>
          {formError ? <p className={errorBannerClass}>{formError}</p> : null}
          <div className="flex gap-2">
            <button
              type="submit"
              className={`${primaryButtonClass} flex-1`}
              disabled={createMutation.isPending || !name.trim() || !phone.trim()}
            >
              {createMutation.isPending ? t("commonSaving") : t("customersCreateSubmit")}
            </button>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => {
                setShowForm(false);
                setFormError(null);
              }}
            >
              {t("commonCancel")}
            </button>
          </div>
        </form>
      ) : null}

      <input
        type="search"
        className={inputClass}
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        placeholder={t("customersSearchPlaceholder")}
        aria-label={t("customersSearchPlaceholder")}
      />
      <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
        <input
          type="checkbox"
          checked={showArchived}
          onChange={(event) => setShowArchived(event.target.checked)}
        />
        {t("customersShowArchived")}
      </label>

      {customersQuery.isPending ? (
        <p className="py-6 text-center text-sm text-slate-500 dark:text-slate-400">{t("commonLoading")}</p>
      ) : customersQuery.isError ? (
        <div className={`${errorBannerClass} space-y-2`}>
          <p>{errorText(customersQuery.error)}</p>
          <button
            type="button"
            className={secondaryButtonClass}
            onClick={() => void customersQuery.refetch()}
          >
            {t("retry")}
          </button>
        </div>
      ) : customers.length === 0 ? (
        <p className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-6 text-center text-xs text-slate-500 dark:text-slate-400">
          {t("customersEmpty")}
        </p>
      ) : (
        <div className="space-y-2">
          {customers.map((customer) => (
            <Link
              key={customer.id}
              to={`/customers/${customer.id}`}
              className={`${cardClass} flex items-center justify-between gap-3 transition hover:border-slate-400`}
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-50">{customer.name}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {customer.phone ||
                    (customer.telegram_username
                      ? `@${customer.telegram_username}`
                      : t("customersTelegramBadge"))}
                </p>
                {customer.note ? (
                  <p className="mt-1 truncate text-xs text-slate-400 dark:text-slate-400">{customer.note}</p>
                ) : null}
              </div>
              <div className="flex shrink-0 flex-col items-end gap-1">
                {customer.is_archived ? (
                  <span className={warnPillClass}>{t("customersArchivedBadge")}</span>
                ) : null}
                {customer.telegram_linked_at ? (
                  <span className={successPillClass}>{t("customersTelegramBadge")}</span>
                ) : null}
                <span className={pillClass}>{t("customersDetails")}</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
