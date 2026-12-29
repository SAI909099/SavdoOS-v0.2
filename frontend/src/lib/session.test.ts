import { beforeEach, describe, expect, it } from "vitest";

import {
  clearSession,
  getAccessToken,
  loadRefreshToken,
  saveSession,
  setAccessToken,
} from "./session";

describe("session storage", () => {
  beforeEach(() => {
    window.localStorage.clear();
    setAccessToken(null);
  });

  it("keeps the access token in memory and persists the refresh token", async () => {
    await saveSession({ access: "access-1", refresh: "refresh-1" });

    expect(getAccessToken()).toBe("access-1");
    expect(await loadRefreshToken()).toBe("refresh-1");
  });

  it("clears both tokens on logout", async () => {
    await saveSession({ access: "access-1", refresh: "refresh-1" });

    await clearSession();

    expect(getAccessToken()).toBeNull();
    expect(await loadRefreshToken()).toBeNull();
  });
});
