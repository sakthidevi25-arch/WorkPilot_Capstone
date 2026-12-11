import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import WelcomeScreen from "./WelcomeScreen";
import { WELCOME_CARDS } from "../lib/constants";

describe("WelcomeScreen", () => {
  it("renders all mode prompt cards", () => {
    render(<WelcomeScreen onSelectCard={vi.fn()} />);

    expect(screen.getByRole("heading", { name: /what can i help you build today/i })).toBeInTheDocument();
    expect(screen.getByText(/your ai engineering partner for code, documentation, testing, and troubleshooting/i)).toBeInTheDocument();
    expect(screen.getAllByRole("button")).toHaveLength(WELCOME_CARDS.length);
    for (const card of WELCOME_CARDS) {
      expect(screen.getByText(card.title)).toBeInTheDocument();
    }
  });

  it("reports the selected card with its mode and prompt", async () => {
    const onSelectCard = vi.fn();
    const user = userEvent.setup();
    render(<WelcomeScreen onSelectCard={onSelectCard} />);

    await user.click(screen.getByRole("button", { name: /test generation/i }));

    expect(onSelectCard).toHaveBeenCalledTimes(1);
    expect(onSelectCard).toHaveBeenCalledWith(
      expect.objectContaining({ mode: "tests", title: "Test Generation" }),
    );
    expect(onSelectCard.mock.calls[0][0].prompt).toContain("Generate unit tests");
  });
});
