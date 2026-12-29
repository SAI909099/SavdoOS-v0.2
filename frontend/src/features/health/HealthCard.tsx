import type { HealthPayload } from "../../lib/api";
import { t } from "../../lib/i18n";

export type HealthState =
  | { kind: "loading" }
  | { kind: "error"; message?: string }
  | { kind: "ready"; payload: HealthPayload };

const TONE = {
  ok: { dot: "bg-emerald-500", label: "healthOk" },
  degraded: { dot: "bg-amber-500", label: "healthDegraded" },
  error: { dot: "bg-red-500", label: "healthError" },
  loading: { dot: "bg-slate-300", label: "healthLoading" },
} as const;

/**
 * Presentational only: the caller owns fetching. That keeps this testable without
 * a network, a router or a query client.
 */
export function HealthCard({ state }: { state: HealthState }) {
  const tone =
    state.kind === "loading"
      ? TONE.loading
      : state.kind === "error"
        ? TONE.error
        : state.payload.status === "ok"
          ? TONE.ok
          : TONE.degraded;

  return (
    <section
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm"
      aria-live="polite"
    >
      <div className="flex items-center gap-3">
        <span className={`h-3 w-3 shrink-0 rounded-full ${tone.dot}`} aria-hidden="true" />
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-50">{t("settingsHealth")}</h2>
          <p className="truncate text-xs text-slate-500 dark:text-slate-400">{t(tone.label)}</p>
        </div>
      </div>

      {state.kind === "ready" ? (
        <dl className="mt-3 space-y-1 text-xs text-slate-600 dark:text-slate-300">
          <div className="flex justify-between gap-3">
            <dt>{t("healthVersion")}</dt>
            <dd className="font-mono">{state.payload.version}</dd>
          </div>
          {Object.entries(state.payload.checks).map(([name, check]) => (
            <div key={name} className="flex justify-between gap-3">
              <dt className="capitalize">{name}</dt>
              <dd className={check.ok ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400"}>
                {check.ok ? "ok" : (check.error ?? "error")}
                {typeof check.latency_ms === "number" ? ` · ${check.latency_ms} ms` : ""}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}

      {state.kind === "error" && state.message ? (
        <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">{state.message}</p>
      ) : null}
    </section>
  );
}
