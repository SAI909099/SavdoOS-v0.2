/**
 * Minimal, dependency-free Telegram WebApp bridge.
 *
 * We only declare the surface we use. The full SDK (`@telegram-apps/sdk`) is added in M2
 * when initData verification is wired up, so this file does not pin us to a moving API.
 */
export interface TelegramSecureStorage {
  getItem: (key: string) => Promise<string | null>;
  setItem: (key: string, value: string) => Promise<void>;
  removeItem: (key: string) => Promise<void>;
}

export interface TelegramWebApp {
  initData: string;
  version: string;
  colorScheme: "light" | "dark";
  SecureStorage?: TelegramSecureStorage;
  ready: () => void;
  expand: () => void;
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

export function getTelegramWebApp(): TelegramWebApp | undefined {
  return window.Telegram?.WebApp;
}

export function isTelegramContext(): boolean {
  return Boolean(getTelegramWebApp()?.initData);
}

export function initTelegram(): void {
  const app = getTelegramWebApp();
  if (!app) return;
  app.ready();
  app.expand();
}
