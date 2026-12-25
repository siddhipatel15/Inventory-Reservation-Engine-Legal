import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import "../src/i18n";
import { StatusBadge } from "../src/components/ui/StatusBadge";
import { CountdownTimer } from "../src/components/ui/CountdownTimer";

describe("UI components", () => {
  it("renders localized status badge", () => {
    render(<StatusBadge status="IN_STOCK" />);
    expect(screen.getByText("In Stock")).toBeInTheDocument();
  });

  it("displays expired label for past timestamp", () => {
    const past = new Date(Date.now() - 10_000).toISOString();
    render(<CountdownTimer expiresAt={past} />);
    expect(screen.getByText("Expired")).toBeInTheDocument();
  });
});
