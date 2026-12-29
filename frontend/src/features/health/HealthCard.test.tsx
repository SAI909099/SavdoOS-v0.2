import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { HealthCard } from "./HealthCard";

describe("HealthCard", () => {
  it("shows a loading label while the probe is in flight", () => {
    render(<HealthCard state={{ kind: "loading" }} />);

    expect(screen.getByText("Tekshirilmoqda…")).toBeInTheDocument();
  });

  it("reports ok with version and per-check status", () => {
    render(
      <HealthCard
        state={{
          kind: "ready",
          payload: {
            status: "ok",
            version: "0.1.0",
            checks: { database: { ok: true, latency_ms: 1.2 } },
          },
        }}
      />,
    );

    expect(screen.getByText("Ishlayapti")).toBeInTheDocument();
    expect(screen.getByText("0.1.0")).toBeInTheDocument();
    expect(screen.getByText(/ok · 1\.2 ms/)).toBeInTheDocument();
  });

  it("distinguishes a degraded dependency from a healthy app", () => {
    render(
      <HealthCard
        state={{
          kind: "ready",
          payload: { status: "degraded", version: "0.1.0", checks: { cache: { ok: false } } },
        }}
      />,
    );

    expect(screen.getByText("Qismiy ishlayapti")).toBeInTheDocument();
    expect(screen.getByText("error")).toBeInTheDocument();
  });

  it("shows a connection error state", () => {
    render(<HealthCard state={{ kind: "error", message: "Network down" }} />);

    expect(screen.getByText("Aloqa yo'q")).toBeInTheDocument();
    expect(screen.getByText("Network down")).toBeInTheDocument();
  });
});
