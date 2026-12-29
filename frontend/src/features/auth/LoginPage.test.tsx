import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthContext, type AuthContextValue } from "./auth-context";
import { LoginPage } from "./LoginPage";

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as unknown as Response;
}

function renderPage(devLogin: AuthContextValue["devLogin"]) {
  const value: AuthContextValue = {
    state: { status: "unauthenticated", expired: false },
    completeOnboarding: vi.fn(async () => undefined),
    devLogin,
    logout: vi.fn(async () => undefined),
  };
  return render(
    <AuthContext.Provider value={value}>
      <LoginPage expired={false} />
    </AuthContext.Provider>,
  );
}

describe("LoginPage local development sign-in", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the local button when the backend enables it and signs in on click", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ data: { telegram: true, dev_login_enabled: true } }),
      ),
    );
    const devLogin = vi.fn(async () => undefined);
    renderPage(devLogin);

    const button = await screen.findByRole("button", {
      name: "Lokal demo sifatida kirish",
    });
    await userEvent.click(button);

    expect(devLogin).toHaveBeenCalledTimes(1);
    expect(
      screen.getByText("Telegram mavjud bo'lmaganda faqat lokal ishlab chiqish uchun."),
    ).toBeInTheDocument();
  });

  it("hides the local button when the backend disables it", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({ data: { telegram: true, dev_login_enabled: false } }),
    );
    vi.stubGlobal("fetch", fetchMock);
    renderPage(vi.fn(async () => undefined));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(
      screen.queryByRole("button", { name: "Lokal demo sifatida kirish" }),
    ).not.toBeInTheDocument();
  });

  it("shows an error and allows another attempt when local login fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ data: { telegram: true, dev_login_enabled: true } }),
      ),
    );
    const devLogin = vi.fn(async () => {
      throw new Error("local login failed");
    });
    renderPage(devLogin);

    const button = await screen.findByRole("button", {
      name: "Lokal demo sifatida kirish",
    });
    await userEvent.click(button);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Lokal kirish mavjud emas yoki server bilan aloqa yo'q.",
    );
    expect(button).toBeEnabled();
  });
});
