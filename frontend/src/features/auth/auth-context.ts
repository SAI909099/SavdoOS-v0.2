import { createContext, useContext } from "react";

import type { AuthUser, ShopSummary } from "../../lib/api";

export type AuthState =
  | { status: "loading" }
  | { status: "unauthenticated"; expired: boolean }
  | { status: "authenticated"; user: AuthUser; shop: ShopSummary | null };

export interface AuthContextValue {
  state: AuthState;
  completeOnboarding: (name: string) => Promise<void>;
  devLogin: () => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
