import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import WelcomeScreen from "./WelcomeScreen";

describe("WelcomeScreen", () => {
  it("renders a welcome message with the user's name and no agent dropdown", () => {
    render(<WelcomeScreen userName="Dinesh Kumar" />);

    expect(screen.getByRole("heading", { name: /welcome, dinesh/i })).toBeInTheDocument();
    expect(
      screen.getByText(/your ai engineering partner for code, documentation, testing, and troubleshooting/i),
    ).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("falls back to a generic greeting without a user name", () => {
    render(<WelcomeScreen />);

    expect(screen.getByRole("heading", { name: /welcome back/i })).toBeInTheDocument();
  });
});
