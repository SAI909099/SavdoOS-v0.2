import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";

import {
  ApiError,
  createShop,
  fetchMe,
  loginWithDev,
  loginWithTelegram,
  logoutRequest,
  refreshSession,
} from "../../lib/api";
import {
  AUTH_EXPIRED_EVENT,
  clearSession,
  getAccessToken,
  loadRefreshToken,
  saveSession,
} from "../../lib/session";
import { getTelegramWebApp } from "../../lib/telegram";
import { AuthContext, type AuthState } from "./auth-context";

export type { AuthState } from "./auth-context";

async function expireSession(
  setState: Dispatch<SetStateAction<AuthState>>,
): Promise<void> {
  await clearSession();
  setState({ status: "unauthenticated", expired: true });
}

async function bootSession(): Promise<AuthState> {
  const refresh = await loadRefreshToken();
  if (refresh) {
    try {
      const tokens = await refreshSession(refresh);
      await saveSession(tokens);
      const me = await fetchMe(tokens.access);
      return { status: "authenticated", user: me.user, shop: me.shop };
    } catch (error) {
      await clearSession();
      if (error instanceof ApiError && error.code === "auth_expired") {
        return { status: "unauthenticated", expired: true };
      }
    }
  }

  const initData = getTelegramWebApp()?.initData ?? "";
  if (initData) {
    try {
      const auth = await loginWithTelegram(initData);
      await saveSession(auth);
      return { status: "authenticated", user: auth.user, shop: auth.shop };
    } catch {
      return { status: "unauthenticated", expired: false };
    }
  }

  return { status: "unauthenticated", expired: false };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });
  const booted = useRef(false);

  useEffect(() => {
    // StrictMode runs effects twice in development. Telegram initData is single-use
    // (replay protection), so boot exactly once per provider instance.
    if (booted.current) return;
    booted.current = true;
    void bootSession().then(setState);
  }, []);

  useEffect(() => {
    const handleExpired = () => {
      void expireSession(setState);
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, handleExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, handleExpired);
  }, []);

  const completeOnboarding = useCallback(async (name: string) => {
    const access = getAccessToken();
    if (!access) {
      await expireSession(setState);
      return;
    }
    try {
      const shop = await createShop(access, name);
      setState((previous) =>
        previous.status === "authenticated" ? { ...previous, shop } : previous,
      );
    } catch (error) {
      if (error instanceof ApiError && error.code === "auth_required") {
        await expireSession(setState);
        return;
      }
      throw error;
    }
  }, []);

  const logout = useCallback(async () => {
    const access = getAccessToken();
    if (access) {
      try {
        await logoutRequest(access);
      } catch {
        // Best effort: local tokens are cleared regardless.
      }
    }
    await clearSession();
    setState({ status: "unauthenticated", expired: false });
  }, []);

  const devLogin = useCallback(async () => {
    const auth = await loginWithDev();
    await saveSession(auth);
    setState({ status: "authenticated", user: auth.user, shop: auth.shop });
  }, []);

  const value = useMemo(
    () => ({ state, completeOnboarding, devLogin, logout }),
    [state, completeOnboarding, devLogin, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
