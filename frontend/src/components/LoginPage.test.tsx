import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import LoginPage from "./LoginPage";

function renderLoginPage() {
  const onSignIn = vi.fn().mockResolvedValue(undefined);
  const onCreateAccount = vi.fn().mockResolvedValue(undefined);
  const onForgotPassword = vi.fn().mockResolvedValue(undefined);
  render(
    <LoginPage
      onSignIn={onSignIn}
      onCreateAccount={onCreateAccount}
      onForgotPassword={onForgotPassword}
    />,
  );
  return { onSignIn, onCreateAccount, onForgotPassword };
}

describe("LoginPage", () => {
  it("renders the sign-in form with forgot password and create account actions", () => {
    renderLoginPage();

    expect(screen.getByRole("heading", { name: /welcome back/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/work email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/^password$/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^sign in$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /forgot password/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /create account/i })).toBeInTheDocument();
  });

  it("validates the email and submits sign-in credentials", async () => {
    const { onSignIn } = renderLoginPage();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText(/work email/i), "not-an-email");
    await user.type(screen.getByLabelText(/^password$/i), "secret");
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    expect(screen.getByRole("alert")).toHaveTextContent(/valid email/i);
    expect(onSignIn).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText(/work email/i));
    await user.type(screen.getByLabelText(/work email/i), "engineer@workpilot.local");
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    expect(onSignIn).toHaveBeenCalledWith("engineer@workpilot.local", "secret");
  });

  it("toggles password visibility", async () => {
    renderLoginPage();
    const user = userEvent.setup();
    const passwordInput = screen.getByLabelText(/^password$/i);

    expect(passwordInput).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("button", { name: /show password/i }));
    expect(passwordInput).toHaveAttribute("type", "text");
    await user.click(screen.getByRole("button", { name: /hide password/i }));
    expect(passwordInput).toHaveAttribute("type", "password");
  });

  it("sends a password reset request and shows confirmation", async () => {
    const { onForgotPassword } = renderLoginPage();
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: /forgot password/i }));
    expect(screen.getByRole("heading", { name: /forgot your password/i })).toBeInTheDocument();

    await user.type(screen.getByLabelText(/work email/i), "engineer@workpilot.local");
    await user.click(screen.getByRole("button", { name: /send reset link/i }));

    expect(onForgotPassword).toHaveBeenCalledWith("engineer@workpilot.local");
    expect(await screen.findByRole("heading", { name: /check your inbox/i })).toBeInTheDocument();
    expect(screen.getByText("engineer@workpilot.local")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /back to sign in/i }));
    expect(screen.getByRole("heading", { name: /welcome back/i })).toBeInTheDocument();
  });

  it("creates an account after validating name, email and matching passwords", async () => {
    const { onCreateAccount } = renderLoginPage();
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: /create account/i }));
    expect(screen.getByRole("heading", { name: /create your account/i })).toBeInTheDocument();

    await user.type(screen.getByLabelText(/full name/i), "Dinesh Kumar");
    await user.type(screen.getByLabelText(/work email/i), "dinesh@company.com");
    await user.type(screen.getByLabelText(/^password$/i), "password123");
    await user.type(screen.getByLabelText(/confirm password/i), "password456");
    await user.click(screen.getByRole("button", { name: /^create account$/i }));

    expect(screen.getByRole("alert")).toHaveTextContent(/do not match/i);
    expect(onCreateAccount).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText(/confirm password/i));
    await user.type(screen.getByLabelText(/confirm password/i), "password123");
    await user.click(screen.getByRole("button", { name: /^create account$/i }));

    expect(onCreateAccount).toHaveBeenCalledWith(
      "Dinesh Kumar",
      "dinesh@company.com",
      "password123",
    );
  });
});
