import { useEffect, useState } from "react";

import { BrandMark } from "../../components/BrandMark";
import { fetchAuthMethods } from "../../lib/api";
import { t } from "../../lib/i18n";
import { cardClass, errorBannerClass, primaryButtonClass } from "../../lib/ui";
import { useAuth } from "./auth-context";

export function LoginPage({ expired }: { expired: boolean }) {
  const { devLogin } = useAuth();
  const [devAvailable, setDevAvailable] = useState(false);
  const [devPending, setDevPending] = useState(false);
  const [devError, setDevError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void fetchAuthMethods(controller.signal)
      .then((methods) => setDevAvailable(methods.dev_login_enabled))
      .catch(() => setDevAvailable(false));
    return () => controller.abort();
  }, []);

  const handleDevLogin = async () => {
    setDevError(false);
    setDevPending(true);
    try {
      await devLogin();
    } catch {
      setDevError(true);
    } finally {
      setDevPending(false);
    }
  };

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-md flex-col items-center justify-center bg-[#f4f7f6] dark:bg-[#070d18] px-5 py-8">
      <div className={`${cardClass} flex w-full flex-col items-center gap-3 p-6 text-center`}>
        <BrandMark className="h-14 w-14" />
        <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-emerald-700 dark:text-emerald-300">
          {t("appName")}
        </p>
        <h1 className="text-lg font-semibold tracking-tight text-slate-950 dark:text-slate-50">
          {expired ? t("authExpiredTitle") : t("authTitle")}
        </h1>
        <p className="text-sm leading-relaxed text-slate-500 dark:text-slate-400">
          {expired ? t("authExpiredBody") : t("authBody")}
        </p>
        {devAvailable ? (
          <div className="mt-2 w-full space-y-2">
            <button
              type="button"
              className={primaryButtonClass}
              onClick={() => void handleDevLogin()}
              disabled={devPending}
            >
              {devPending ? t("authDevSubmitting") : t("authDevSubmit")}
            </button>
            <p className="text-xs leading-relaxed text-slate-500 dark:text-slate-400">{t("authDevHint")}</p>
            {devError ? (
              <p role="alert" className={errorBannerClass}>
                {t("authDevError")}
              </p>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
