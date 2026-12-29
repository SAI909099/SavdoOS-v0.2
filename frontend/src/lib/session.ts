/**
 * Session storage. The access token lives in memory only; the refresh token is
 * persisted in Telegram SecureStorage when available, with a localStorage fallback
 * for browsers and older Telegram clients (docs/SECURITY.md §1).
 */
import { getTelegramWebApp } from "./telegram";

const REFRESH_KEY = "savdoos.refresh";
export const AUTH_EXPIRED_EVENT = "savdoos:session-expired";

let accessToken: string | null = null;

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

async function persistRefreshToken(token: string): Promise<void> {
  const secureStorage = getTelegramWebApp()?.SecureStorage;
  if (secureStorage) {
    try {
      await secureStorage.setItem(REFRESH_KEY, token);
      return;
    } catch {
      // Older/desktop clients may expose the API but fail; fall back below.
    }
  }
  try {
    window.localStorage.setItem(REFRESH_KEY, token);
  } catch {
    // Storage may be disabled; the session then lasts until the app is closed.
  }
}

export async function saveSession(tokens: {
  access: string;
  refresh: string;
}): Promise<void> {
  accessToken = tokens.access;
  await persistRefreshToken(tokens.refresh);
}

export async function loadRefreshToken(): Promise<string | null> {
  const secureStorage = getTelegramWebApp()?.SecureStorage;
  if (secureStorage) {
    try {
      const stored = await secureStorage.getItem(REFRESH_KEY);
      if (stored) return stored;
    } catch {
      // fall through to localStorage
    }
  }
  try {
    return window.localStorage.getItem(REFRESH_KEY);
  } catch {
    return null;
  }
}

export async function clearSession(): Promise<void> {
  accessToken = null;
  const secureStorage = getTelegramWebApp()?.SecureStorage;
  if (secureStorage) {
    try {
      await secureStorage.removeItem(REFRESH_KEY);
    } catch {
      // ignore
    }
  }
  try {
    window.localStorage.removeItem(REFRESH_KEY);
  } catch {
    // ignore
  }
}
