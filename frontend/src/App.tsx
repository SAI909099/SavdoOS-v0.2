import { useEffect, useState } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";

import { AppIcon, type IconName } from "./components/AppIcon";
import { BrandMark } from "./components/BrandMark";
import { useAuth } from "./features/auth/auth-context";
import { LoginPage } from "./features/auth/LoginPage";
import { OnboardingPage } from "./features/auth/OnboardingPage";
import { t } from "./lib/i18n";
import { AccountingPage } from "./pages/AccountingPage";
import { CustomerDetailPage } from "./pages/CustomerDetailPage";
import { CustomersPage } from "./pages/CustomersPage";
import { InventoryPage } from "./pages/InventoryPage";
import { PosPage } from "./pages/PosPage";
import { ProductsPage } from "./pages/ProductsPage";
import { PurchasesPage } from "./pages/PurchasesPage";
import { SaleDetailPage, SalesPage } from "./pages/SalesPage";
import { SettingsPage } from "./pages/SettingsPage";

const primaryNav: Array<{ to: string; label: string; icon: IconName; end?: boolean; primary?: boolean }> =
  [
    { to: "/", label: t("navPos"), icon: "pos", end: true, primary: true },
    { to: "/products", label: t("navProducts"), icon: "products" },
    { to: "/sales", label: t("navSales"), icon: "sales" },
    { to: "/accounting", label: t("navAccounting"), icon: "report" },
  ];

const menuNav: Array<{ to: string; label: string; icon: IconName }> = [
  { to: "/customers", label: t("navCustomers"), icon: "customers" },
  { to: "/inventory", label: t("navInventory"), icon: "inventory" },
  { to: "/purchases", label: t("navPurchases"), icon: "purchases" },
  { to: "/settings", label: t("navSettings"), icon: "settings" },
];

const menuRoutes = menuNav.map((item) => item.to);

function primaryNavClass(isActive: boolean, isPrimary = false) {
  return `group flex min-h-[52px] min-w-0 flex-col items-center justify-center gap-1 rounded-2xl px-1 py-1.5 text-[10px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 ${
    isActive
      ? "font-semibold text-emerald-700 dark:text-emerald-300"
      : "font-medium text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-100"
  } ${isPrimary && !isActive ? "text-slate-700 dark:text-slate-200" : ""}`;
}

function primaryIconClass(isActive: boolean, isPrimary = false) {
  if (isPrimary) {
    return `flex h-8 w-10 items-center justify-center rounded-xl transition-colors ${
      isActive
        ? "bg-emerald-600 text-white shadow-[0_8px_18px_-8px_rgba(5,150,105,0.9)] dark:bg-emerald-500 dark:text-slate-950"
        : "bg-slate-900 text-white group-hover:bg-emerald-600 dark:bg-slate-100 dark:text-slate-950 dark:group-hover:bg-emerald-400"
    }`;
  }
  return `flex h-8 w-10 items-center justify-center rounded-xl transition-colors ${
    isActive
      ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300"
      : "text-slate-500 dark:text-slate-400 group-hover:bg-slate-100 dark:group-hover:bg-slate-800"
  }`;
}

export default function App() {
  const { state } = useAuth();
  const location = useLocation();
  const [menuPath, setMenuPath] = useState<string | null>(null);
  const menuOpen = menuPath === location.pathname;
  const closeMenu = () => setMenuPath(null);

  const isMenuRoute = menuRoutes.some(
    (route) => location.pathname === route || location.pathname.startsWith(`${route}/`),
  );

  useEffect(() => {
    if (!menuOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuPath(null);
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [menuOpen]);

  if (state.status === "loading") {
    return (
      <div className="mx-auto flex min-h-dvh w-full max-w-md items-center justify-center bg-[#f4f7f6] dark:bg-[#070d18] text-sm text-slate-500 dark:text-slate-400">
        {t("authLoading")}
      </div>
    );
  }

  if (state.status === "unauthenticated") {
    return <LoginPage expired={state.expired} />;
  }

  if (!state.shop) {
    return <OnboardingPage />;
  }

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-md flex-col bg-[#f4f7f6] dark:bg-[#070d18] text-slate-900 dark:text-slate-50 shadow-[0_0_80px_-40px_rgba(15,23,42,0.35)]">
      <header className="sticky top-0 z-30 border-b border-slate-200/70 dark:border-slate-800 bg-white/85 dark:bg-slate-950/85 backdrop-blur-xl">
        <div className="flex items-center gap-3 px-4 pb-2.5 pt-[calc(0.7rem+env(safe-area-inset-top))]">
          <BrandMark />
          <div className="min-w-0 flex-1">
            <p className="text-[15px] font-semibold leading-tight tracking-tight text-slate-950 dark:text-slate-50">
              {t("appName")}
            </p>
            <p className="truncate text-[11px] font-medium leading-tight text-slate-500 dark:text-slate-400">
              {state.shop.name}
            </p>
          </div>
          <span className="flex items-center gap-1.5 rounded-full bg-emerald-50 dark:bg-emerald-500/10 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
            {t("headerActive")}
          </span>
        </div>
      </header>

      <main className="flex-1 px-4 pb-[calc(6.75rem+env(safe-area-inset-bottom))] pt-4">
        <Routes>
          <Route path="/" element={<PosPage />} />
          <Route path="/products" element={<ProductsPage />} />
          <Route path="/sales" element={<SalesPage />} />
          <Route path="/sales/:saleId" element={<SaleDetailPage />} />
          <Route path="/customers" element={<CustomersPage />} />
          <Route path="/customers/:customerId" element={<CustomerDetailPage />} />
          <Route path="/inventory" element={<InventoryPage />} />
          <Route path="/purchases" element={<PurchasesPage />} />
          <Route path="/accounting" element={<AccountingPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </main>

      <nav
        aria-label={t("navPrimary")}
        className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200/80 dark:border-slate-800 bg-white/95 dark:bg-slate-950/95 backdrop-blur-xl"
      >
        <div className="mx-auto grid w-full max-w-md grid-cols-5 gap-1 px-2 pt-1.5 pb-[calc(0.35rem+env(safe-area-inset-bottom))]">
          {primaryNav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => primaryNavClass(isActive, item.primary)}
            >
              {({ isActive }) => (
                <>
                  <span className={primaryIconClass(isActive, item.primary)}>
                    <AppIcon name={item.icon} className="h-[19px] w-[19px]" />
                  </span>
                  <span className="max-w-full truncate">{item.label}</span>
                </>
              )}
            </NavLink>
          ))}
          <button
            type="button"
            aria-haspopup="dialog"
            aria-expanded={menuOpen}
            onClick={() => setMenuPath(menuOpen ? null : location.pathname)}
            className={`group flex min-h-[52px] min-w-0 flex-col items-center justify-center gap-1 rounded-2xl px-1 py-1.5 text-[10px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 ${
              menuOpen || isMenuRoute
                ? "text-emerald-700 dark:text-emerald-300"
                : "text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-100"
            }`}
          >
            <span
              className={`flex h-8 w-10 items-center justify-center rounded-xl transition-colors ${
                menuOpen || isMenuRoute
                  ? "bg-emerald-50 dark:bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                  : "text-slate-500 dark:text-slate-400 group-hover:bg-slate-100 dark:group-hover:bg-slate-800"
              }`}
            >
              <AppIcon name="menu" className="h-[19px] w-[19px]" />
            </span>
            <span className="max-w-full truncate">{t("navMenu")}</span>
          </button>
        </div>
      </nav>

      {menuOpen ? (
        <div className="fixed inset-0 z-40">
          <button
            type="button"
            aria-label={t("menuClose")}
            className="menu-backdrop absolute inset-0 h-full w-full bg-slate-950/35 backdrop-blur-[2px]"
            onClick={closeMenu}
          />
          <section
            role="dialog"
            aria-modal="true"
            aria-label={t("menuTitle")}
            className="menu-sheet absolute inset-x-0 bottom-0 mx-auto w-full max-w-md rounded-t-[28px] border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-4 pb-[calc(1rem+env(safe-area-inset-bottom))] pt-3 shadow-[0_-24px_60px_-30px_rgba(15,23,42,0.45)]"
          >
            <div className="mx-auto h-1 w-10 rounded-full bg-slate-200 dark:bg-slate-700" />
            <div className="mt-3 flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold tracking-tight text-slate-950 dark:text-slate-50">
                  {t("menuTitle")}
                </h2>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{t("menuSubtitle")}</p>
              </div>
              <button
                type="button"
                onClick={closeMenu}
                className="tap-target flex items-center justify-center rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 transition hover:bg-slate-200 dark:hover:bg-slate-700"
                aria-label={t("menuClose")}
              >
                <AppIcon name="close" className="h-5 w-5" />
              </button>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-2">
              {menuNav.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={closeMenu}
                  className={({ isActive }) =>
                    `flex min-h-[76px] flex-col justify-between rounded-2xl border p-3 transition ${
                      isActive
                        ? "border-emerald-200 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/10 text-emerald-800 dark:text-emerald-200"
                        : "border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 text-slate-700 dark:text-slate-200 hover:border-slate-300 dark:hover:border-slate-600 hover:bg-white dark:hover:bg-slate-800"
                    }`
                  }
                >
                  <AppIcon name={item.icon} className="h-5 w-5" />
                  <span className="text-sm font-semibold">{item.label}</span>
                </NavLink>
              ))}
            </div>
          </section>
        </div>
      ) : null}
    </div>
  );
}
