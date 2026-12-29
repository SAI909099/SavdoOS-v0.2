import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "./AuthProvider";
import { useAuth } from "./auth-context";

function Probe() {
  const { state, devLogin } = useAuth();
  if (state.status === "authenticated") {
    return <p>{`authenticated:${state.shop?.name ?? "no-shop"}`}</p>;
  }
  return (
    <>
      <p>{state.status}</p>
      <button type="button" onClick={() => void devLogin()}>
        dev-login
      </button>
    </>
  );
}

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as unknown as Response;
}

describe("AuthProvider boot", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("falls back to the login screen without a stored session", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    );

    expect(await screen.findByText("unauthenticated")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("restores the session from the stored refresh token", async () => {
    window.localStorage.setItem("savdoos.refresh", "refresh-1");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ data: { access: "a1", refresh: "r2" } }))
      .mockResolvedValueOnce(
        jsonResponse({
          data: {
            user: {
              id: "u1",
              telegram_id: 1,
              first_name: "Ali",
              last_name: "Valiyev",
              phone: "",
              language: "uz",
            },
            shop: { id: "s1", name: "Baraka Savdo", role: "owner" },
            onboarding_required: false,
          },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    );

    expect(await screen.findByText("authenticated:Baraka Savdo")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("signs in through the local development endpoint and stores its session", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        data: {
          access: "a1",
          refresh: "r2",
          user: {
            id: "u1",
            telegram_id: 900000001,
            first_name: "Lokal",
            last_name: "Foydalanuvchi",
            phone: "",
            language: "uz",
          },
          shop: { id: "s1", name: "Baraka Savdo", role: "owner" },
          onboarding_required: false,
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    );

    expect(await screen.findByText("unauthenticated")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "dev-login" }));

    expect(await screen.findByText("authenticated:Baraka Savdo")).toBeInTheDocument();
    await waitFor(() => {
      expect(window.localStorage.getItem("savdoos.refresh")).toBe("r2");
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/dev",
      expect.objectContaining({ method: "POST" }),
    );
  });
});
