import { useEffect, useId, useRef, useState } from "react";

import { AppIcon } from "../../components/AppIcon";
import { t } from "../../lib/i18n";
import { inputClass, labelClass } from "../../lib/ui";

export interface PeriodControlsProps {
  dateFrom: string;
  dateTo: string;
  today: string;
  monthStart: string;
  onDateFromChange: (value: string) => void;
  onDateToChange: (value: string) => void;
  onPreset: (from: string, to: string) => void;
}

export function PeriodControls({
  dateFrom,
  dateTo,
  today,
  monthStart,
  onDateFromChange,
  onDateToChange,
  onPreset,
}: PeriodControlsProps) {
  const [rangeOpen, setRangeOpen] = useState(false);
  const rangeWrapperRef = useRef<HTMLDivElement>(null);
  const rangeButtonRef = useRef<HTMLButtonElement>(null);
  const rangeId = useId();
  const fromId = useId();
  const toId = useId();

  const isToday = dateFrom === today && dateTo === today;
  const isMonth = dateFrom === monthStart && dateTo === today;
  const isAllTime = dateFrom === "" && dateTo === "";
  const isCustom = !isToday && !isMonth && !isAllTime;

  useEffect(() => {
    if (!rangeOpen) return;
    const handlePointerDown = (event: PointerEvent) => {
      if (!rangeWrapperRef.current?.contains(event.target as Node)) setRangeOpen(false);
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setRangeOpen(false);
      rangeButtonRef.current?.focus();
    };
    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [rangeOpen]);

  const choosePreset = (from: string, to: string) => {
    onPreset(from, to);
    setRangeOpen(false);
  };

  const presetButtonClass = (active: boolean) =>
    `tap-target min-w-0 whitespace-nowrap rounded-xl px-1 py-2 text-[11px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/60 ${
      active
        ? "bg-emerald-700 text-white shadow-[0_8px_18px_-10px_rgba(5,150,105,0.9)] dark:bg-emerald-500 dark:text-slate-950"
        : "text-slate-600 hover:bg-slate-50 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/70 dark:hover:text-slate-100"
    }`;

  const rangeButtonClass = `tap-target inline-flex min-w-0 items-center justify-center gap-1.5 rounded-2xl border px-2.5 py-2 text-[11px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 ${
    isCustom
      ? "border-emerald-700 bg-emerald-700 text-white shadow-[0_8px_18px_-10px_rgba(5,150,105,0.9)] dark:border-emerald-400 dark:bg-emerald-500 dark:text-slate-950"
      : rangeOpen
        ? "border-emerald-400 bg-emerald-50 text-emerald-700 dark:border-emerald-500/50 dark:bg-emerald-500/10 dark:text-emerald-200"
        : "border-slate-200/80 bg-white text-slate-600 hover:border-emerald-200 hover:text-emerald-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-emerald-500/30 dark:hover:text-emerald-300"
  }`;

  return (
    <div
      className="flex flex-wrap items-center gap-2"
      role="group"
      aria-label={t("accountingPeriod")}
    >
      <div className="grid min-w-0 flex-1 grid-cols-3 gap-1 rounded-2xl border border-slate-200/80 bg-white p-1 shadow-[0_10px_30px_-24px_rgba(15,23,42,0.35)] dark:border-slate-800 dark:bg-slate-900">
        <button
          type="button"
          aria-pressed={isToday}
          className={presetButtonClass(isToday)}
          onClick={() => choosePreset(today, today)}
        >
          {t("accountingToday")}
        </button>
        <button
          type="button"
          aria-pressed={isMonth}
          className={presetButtonClass(isMonth)}
          onClick={() => choosePreset(monthStart, today)}
        >
          {t("accountingMonth")}
        </button>
        <button
          type="button"
          aria-pressed={isAllTime}
          className={presetButtonClass(isAllTime)}
          onClick={() => choosePreset("", "")}
        >
          {t("accountingAllTime")}
        </button>
      </div>

      <div
        ref={rangeWrapperRef}
        className="relative w-full min-w-0 min-[360px]:w-auto min-[360px]:shrink-0"
      >
        <button
          ref={rangeButtonRef}
          type="button"
          aria-expanded={rangeOpen}
          aria-controls={rangeId}
          className={`${rangeButtonClass} w-full`}
          onClick={() => setRangeOpen((open) => !open)}
        >
          <AppIcon name="calendar" className="hidden h-3.5 w-3.5 shrink-0 min-[380px]:block" />
          <span className="truncate">{t("accountingCustomRange")}</span>
          <AppIcon
            name="chevronDown"
            className={`h-3.5 w-3.5 shrink-0 transition-transform ${rangeOpen ? "rotate-180" : ""}`}
          />
        </button>

        <div
          id={rangeId}
          hidden={!rangeOpen}
          className="absolute end-0 top-full z-20 mt-2 w-[min(19rem,calc(100vw-2rem))] rounded-2xl border border-slate-200/80 bg-white p-3 shadow-[0_24px_55px_-20px_rgba(15,23,42,0.45)] dark:border-slate-700 dark:bg-slate-900 dark:shadow-[0_24px_55px_-20px_rgba(0,0,0,0.85)]"
        >
          <div className="grid grid-cols-2 gap-2">
            <div className="min-w-0">
              <label className={labelClass} htmlFor={fromId}>
                {t("salesDateFrom")}
              </label>
              <input
                id={fromId}
                type="date"
                className={`${inputClass} min-w-0 px-2.5 py-2.5 text-[11px]`}
                value={dateFrom}
                max={dateTo || undefined}
                onChange={(event) => onDateFromChange(event.target.value)}
              />
            </div>
            <div className="min-w-0">
              <label className={labelClass} htmlFor={toId}>
                {t("salesDateTo")}
              </label>
              <input
                id={toId}
                type="date"
                className={`${inputClass} min-w-0 px-2.5 py-2.5 text-[11px]`}
                value={dateTo}
                min={dateFrom || undefined}
                onChange={(event) => onDateToChange(event.target.value)}
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
