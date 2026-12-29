import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { BrandMark } from "../../components/BrandMark";
import { t } from "../../lib/i18n";
import { cardClass, inputClass, pageTitleClass, primaryButtonClass } from "../../lib/ui";
import { useAuth } from "./auth-context";

const schema = z.object({
  name: z
    .string()
    .trim()
    .min(2, t("onboardingNameError"))
    .max(120, t("onboardingNameError")),
});

type FormValues = z.infer<typeof schema>;

export function OnboardingPage() {
  const { completeOnboarding } = useAuth();
  const [failed, setFailed] = useState(false);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { name: "" },
  });

  const onSubmit = handleSubmit(async (values) => {
    setFailed(false);
    try {
      await completeOnboarding(values.name);
    } catch {
      setFailed(true);
    }
  });

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center bg-[#f4f7f6] dark:bg-[#070d18] px-5 py-8">
      <div className="mb-4 flex items-center gap-3">
        <BrandMark />
        <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-emerald-700 dark:text-emerald-300">
          {t("appName")}
        </p>
      </div>
      <div className={`${cardClass} p-5`}>
        <h1 className={pageTitleClass}>{t("onboardingTitle")}</h1>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-500 dark:text-slate-400">{t("onboardingBody")}</p>

        <form className="mt-6 space-y-4" onSubmit={(event) => void onSubmit(event)} noValidate>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-600 dark:text-slate-300" htmlFor="shop-name">
              {t("onboardingNameLabel")}
            </label>
            <input
              id="shop-name"
              className={inputClass}
              placeholder={t("onboardingNamePlaceholder")}
              autoComplete="organization"
              autoFocus
              aria-invalid={Boolean(errors.name)}
              {...register("name")}
            />
            {errors.name?.message ? (
              <p className="mt-1 text-xs text-red-600 dark:text-red-400">{errors.name.message}</p>
            ) : null}
          </div>

          {failed ? (
            <p className="rounded-2xl bg-red-50 dark:bg-red-500/10 px-3.5 py-2.5 text-xs text-red-700 dark:text-red-300">
              {t("errorGeneric")}
            </p>
          ) : null}

          <button type="submit" disabled={isSubmitting} className={primaryButtonClass}>
            {isSubmitting ? t("onboardingSubmitting") : t("onboardingSubmit")}
          </button>
        </form>
      </div>
    </div>
  );
}
