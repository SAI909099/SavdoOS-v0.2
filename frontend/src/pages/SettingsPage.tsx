import { useQuery } from "@tanstack/react-query";

import { useAuth } from "../features/auth/auth-context";
import { HealthCard, type HealthState } from "../features/health/HealthCard";
import { fetchHealth } from "../lib/api";
import { roleLabel, t } from "../lib/i18n";

export function SettingsPage() {
  const { state, logout } = useAuth();
  const query = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => fetchHealth(signal),
    retry: 1,
    refetchInterval: 30_000,
  });

  const healthState: HealthState = query.isPending
    ? { kind: "loading" }
    : query.isError
      ? { kind: "error", message: t("errorGeneric") }
      : { kind: "ready", payload: query.data };

  const user = state.status === "authenticated" ? state.user : null;
  const shop = state.status === "authenticated" ? state.shop : null;
  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(" ");

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold">{t("settingsTitle")}</h1>

      {user && shop ? (
        <section className="space-y-3 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <h2 className="text-xs font-medium uppercase tracking-wide text-slate-400 dark:text-slate-400">
            {t("settingsAccount")}
          </h2>
          <dl className="space-y-2 text-sm">
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-slate-500 dark:text-slate-400">{t("settingsShop")}</dt>
              <dd className="truncate font-medium text-slate-900 dark:text-slate-50">{shop.name}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-slate-500 dark:text-slate-400">{t("settingsRole")}</dt>
              <dd className="font-medium text-slate-900 dark:text-slate-50">{roleLabel(shop.role)}</dd>
            </div>
            {fullName ? (
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-slate-500 dark:text-slate-400">{t("settingsAccount")}</dt>
                <dd className="truncate font-medium text-slate-900 dark:text-slate-50">{fullName}</dd>
              </div>
            ) : null}
          </dl>
          <button
            type="button"
            onClick={() => void logout()}
            className="tap-target w-full rounded-xl border border-slate-300 dark:border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-700 dark:text-slate-200 transition hover:bg-slate-50 dark:hover:bg-slate-800/60"
          >
            {t("settingsLogout")}
          </button>
        </section>
      ) : null}

      <HealthCard state={healthState} />
      <p className="px-1 text-xs text-slate-500 dark:text-slate-400">{t("settingsHealthHint")}</p>
    </div>
  );
}
