import { t } from "../../lib/i18n";
import { errorBannerClass, secondaryButtonClass } from "../../lib/ui";

export function ReportError({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div role="alert" className={`${errorBannerClass} flex flex-wrap items-center justify-between gap-3`}>
      <p className="min-w-0 flex-1">{message}</p>
      <button type="button" className={secondaryButtonClass} onClick={onRetry}>
        {t("retry")}
      </button>
    </div>
  );
}

export function ReportSkeleton() {
  return (
    <div aria-busy="true" aria-live="polite" className="space-y-4">
      <span className="sr-only">{t("commonLoading")}</span>
      <div className="h-[252px] rounded-[26px] bg-emerald-900/15 motion-safe:animate-pulse dark:bg-slate-800/60" />
      <div className="h-[206px] rounded-[20px] border border-slate-200/80 bg-white motion-safe:animate-pulse dark:border-slate-800 dark:bg-slate-900">
        <div className="space-y-3 p-4">
          <div className="h-3 w-40 rounded-full bg-slate-200 dark:bg-slate-800" />
          <div className="grid grid-cols-3 gap-3 pt-2">
            {[0, 1, 2].map((item) => (
              <div key={item} className="space-y-2">
                <div className="h-2.5 w-12 rounded-full bg-slate-200 dark:bg-slate-800" />
                <div className="h-3 w-full rounded-full bg-slate-200 dark:bg-slate-800" />
              </div>
            ))}
          </div>
          <div className="h-2.5 rounded-full bg-slate-200 dark:bg-slate-800" />
        </div>
      </div>
    </div>
  );
}
