import { useState, type FormEvent, type ReactNode } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Bug,
  CheckCircle2,
  Eye,
  EyeOff,
  FileText,
  Loader2,
  LockKeyhole,
  Mail,
  ShieldCheck,
  Sparkles,
  User,
  UserPlus,
} from "lucide-react";

type AuthMode = "signin" | "signup" | "forgot";

interface LoginPageProps {
  onSignIn: (email: string, password: string) => Promise<void>;
  onCreateAccount: (name: string, email: string, password: string) => Promise<void>;
  onForgotPassword: (email: string) => Promise<void>;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const FEATURES = [
  {
    icon: BookOpen,
    title: "Project documentation",
    description: "Answers grounded in your indexed project documents.",
  },
  {
    icon: Bug,
    title: "Incident investigation",
    description: "Historical evidence and triage guidance in one place.",
  },
  {
    icon: FileText,
    title: "Reports & code tools",
    description: "Generate reports, tests and documentation proposals.",
  },
];

function ErrorAlert({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2 rounded-[10px] border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs leading-5 text-rose-700"
    >
      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <span className="min-w-0 flex-1">{message}</span>
    </div>
  );
}

function LabelRow({
  htmlFor,
  children,
  action,
}: {
  htmlFor: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="mb-1.5 flex items-center justify-between gap-3">
      <label htmlFor={htmlFor} className="text-xs font-medium text-slate-700">
        {children}
      </label>
      {action}
    </div>
  );
}

export default function LoginPage({
  onSignIn,
  onCreateAccount,
  onForgotPassword,
}: LoginPageProps) {
  const [mode, setMode] = useState<AuthMode>("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resetSentTo, setResetSentTo] = useState<string | null>(null);

  const switchMode = (nextMode: AuthMode) => {
    setMode(nextMode);
    setError(null);
    setResetSentTo(null);
    setPassword("");
    setConfirmPassword("");
    setShowPassword(false);
  };

  const handleSignInSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      setError("Enter your work email to sign in.");
      return;
    }
    if (!EMAIL_PATTERN.test(trimmedEmail)) {
      setError("Enter a valid email address.");
      return;
    }
    if (!password) {
      setError("Enter your password to sign in.");
      return;
    }
    setBusy(true);
    try {
      await onSignIn(trimmedEmail, password);
    } catch (submitError) {
      setError(
        submitError instanceof Error ? submitError.message : "Could not sign you in. Try again.",
      );
    } finally {
      setBusy(false);
    }
  };

  const handleSignUpSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    const trimmedName = name.trim();
    const trimmedEmail = email.trim();
    if (!trimmedName) {
      setError("Enter your full name to create an account.");
      return;
    }
    if (!EMAIL_PATTERN.test(trimmedEmail)) {
      setError("Enter a valid email address.");
      return;
    }
    if (password.length < 8) {
      setError("Use at least 8 characters for your password.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Your passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await onCreateAccount(trimmedName, trimmedEmail, password);
    } catch (submitError) {
      setError(
        submitError instanceof Error
          ? submitError.message
          : "Could not create your account. Try again.",
      );
    } finally {
      setBusy(false);
    }
  };

  const handleForgotSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    const trimmedEmail = email.trim();
    if (!EMAIL_PATTERN.test(trimmedEmail)) {
      setError("Enter the email address linked to your account.");
      return;
    }
    setBusy(true);
    try {
      await onForgotPassword(trimmedEmail);
      setResetSentTo(trimmedEmail);
    } catch (submitError) {
      setError(
        submitError instanceof Error
          ? submitError.message
          : "Could not send reset instructions. Try again.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen w-full items-center justify-center bg-[#EDE9FE] px-4 py-8 sm:px-6">
      <div className="grid w-full max-w-5xl overflow-hidden rounded-[16px] border border-slate-200 bg-[#FBF9FF] shadow-[0_18px_45px_rgba(16,24,40,0.08)] lg:grid-cols-[1.02fr_1fr]">
        <aside className="relative hidden flex-col justify-between overflow-hidden bg-[#F0EDFF] p-10 lg:flex">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-white/55"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-28 -left-20 h-64 w-64 rounded-full bg-white/40"
          />

          <div className="relative">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-brand-500 shadow-sm">
                <Sparkles className="h-4 w-4 text-white" />
              </div>
              <div>
                <p className="text-sm font-semibold tracking-tight text-slate-900">TechPilot AI</p>
                <p className="text-[10px] uppercase tracking-wider text-slate-500">
                  AI engineering copilot
                </p>
              </div>
            </div>

            <p className="mt-12 max-w-sm text-3xl font-semibold leading-tight tracking-[-0.03em] text-slate-950">
              Your AI engineering partner, ready when you are.
            </p>
            <p className="mt-3 max-w-sm text-sm leading-6 text-[#5c5775]">
              Code, documentation, incidents and reports live in one local-first workspace.
            </p>

            <ul className="mt-9 space-y-4">
              {FEATURES.map((feature) => {
                const Icon = feature.icon;
                return (
                  <li key={feature.title} className="flex items-start gap-3">
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[10px] border border-white/80 bg-[#FBF9FF] text-brand-600 shadow-sm">
                      <Icon className="h-4 w-4" />
                    </span>
                    <span>
                      <span className="block text-[13px] font-semibold text-slate-900">
                        {feature.title}
                      </span>
                      <span className="mt-0.5 block text-xs leading-5 text-[#5c5775]">
                        {feature.description}
                      </span>
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>

          <div className="relative flex items-center gap-2 text-[11px] text-[#5c5775]">
            <ShieldCheck className="h-3.5 w-3.5 text-teal-600" />
            Local-first demo workspace. Credentials stay on this device.
          </div>
        </aside>

        <div className="flex flex-col justify-center px-6 py-10 sm:px-10 lg:px-12">
          <div className="mx-auto w-full max-w-[380px]">
            <div className="mb-8 flex items-center gap-2.5 lg:hidden">
              <div className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-brand-500 shadow-sm">
                <Sparkles className="h-4 w-4 text-white" />
              </div>
              <div>
                <p className="text-sm font-semibold tracking-tight text-slate-900">TechPilot AI</p>
                <p className="text-[10px] uppercase tracking-wider text-slate-500">
                  AI engineering copilot
                </p>
              </div>
            </div>

            {mode === "signin" && (
              <div className="animate-fade-up">
                <h1 className="text-2xl font-semibold tracking-[-0.02em] text-slate-950">
                  Welcome back
                </h1>
                <p className="mt-2 text-sm text-slate-500">
                  Sign in to continue to your TechPilot AI workspace.
                </p>

                <form className="mt-7 space-y-4" onSubmit={handleSignInSubmit} noValidate>
                  {error && <ErrorAlert message={error} />}

                  <div>
                    <LabelRow htmlFor="signin-email">Work email</LabelRow>
                    <div className="relative">
                      <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input
                        id="signin-email"
                        type="email"
                        value={email}
                        onChange={(event) => setEmail(event.target.value)}
                        placeholder="you@company.com"
                        autoComplete="email"
                        className="field pl-10"
                        disabled={busy}
                      />
                    </div>
                  </div>

                  <div>
                    <LabelRow
                      htmlFor="signin-password"
                      action={
                        <button
                          type="button"
                          onClick={() => switchMode("forgot")}
                          className="text-xs font-medium text-brand-600 transition hover:text-brand-700 focus:outline-none focus-visible:underline"
                        >
                          Forgot password?
                        </button>
                      }
                    >
                      Password
                    </LabelRow>
                    <div className="relative">
                      <LockKeyhole className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input
                        id="signin-password"
                        type={showPassword ? "text" : "password"}
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        placeholder="Enter your password"
                        autoComplete="current-password"
                        className="field pl-10 pr-10"
                        disabled={busy}
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((value) => !value)}
                        aria-label={showPassword ? "Hide password" : "Show password"}
                        className="absolute right-2 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-md text-slate-400 transition hover:bg-slate-100 hover:text-slate-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                      >
                        {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    </div>
                  </div>

                  <button type="submit" disabled={busy} className="primary-button w-full py-2.5">
                    {busy ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Signing in…
                      </>
                    ) : (
                      <>
                        Sign in
                        <ArrowRight className="h-4 w-4" />
                      </>
                    )}
                  </button>
                </form>

                <div className="mt-7 flex items-center gap-3 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                  <span className="h-px flex-1 bg-slate-200" />
                  New to TechPilot?
                  <span className="h-px flex-1 bg-slate-200" />
                </div>

                <button
                  type="button"
                  onClick={() => switchMode("signup")}
                  className="ghost-button mt-4 w-full py-2.5"
                >
                  <UserPlus className="h-4 w-4" />
                  Create account
                </button>

                <p className="mt-5 text-center text-[11px] leading-5 text-slate-400">
                  Demo workspace: any work email and password signs you in locally.
                </p>
              </div>
            )}

            {mode === "signup" && (
              <div className="animate-fade-up">
                <h1 className="text-2xl font-semibold tracking-[-0.02em] text-slate-950">
                  Create your account
                </h1>
                <p className="mt-2 text-sm text-slate-500">
                  Set up your TechPilot AI workspace in a few seconds.
                </p>

                <form className="mt-7 space-y-4" onSubmit={handleSignUpSubmit} noValidate>
                  {error && <ErrorAlert message={error} />}

                  <div>
                    <LabelRow htmlFor="signup-name">Full name</LabelRow>
                    <div className="relative">
                      <User className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input
                        id="signup-name"
                        type="text"
                        value={name}
                        onChange={(event) => setName(event.target.value)}
                        placeholder="Your name"
                        autoComplete="name"
                        className="field pl-10"
                        disabled={busy}
                      />
                    </div>
                  </div>

                  <div>
                    <LabelRow htmlFor="signup-email">Work email</LabelRow>
                    <div className="relative">
                      <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input
                        id="signup-email"
                        type="email"
                        value={email}
                        onChange={(event) => setEmail(event.target.value)}
                        placeholder="you@company.com"
                        autoComplete="email"
                        className="field pl-10"
                        disabled={busy}
                      />
                    </div>
                  </div>

                  <div>
                    <LabelRow htmlFor="signup-password">Password</LabelRow>
                    <div className="relative">
                      <LockKeyhole className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input
                        id="signup-password"
                        type={showPassword ? "text" : "password"}
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        placeholder="At least 8 characters"
                        autoComplete="new-password"
                        className="field pl-10 pr-10"
                        disabled={busy}
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((value) => !value)}
                        aria-label={showPassword ? "Hide password" : "Show password"}
                        className="absolute right-2 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-md text-slate-400 transition hover:bg-slate-100 hover:text-slate-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                      >
                        {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    </div>
                  </div>

                  <div>
                    <LabelRow htmlFor="signup-confirm">Confirm password</LabelRow>
                    <div className="relative">
                      <LockKeyhole className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                      <input
                        id="signup-confirm"
                        type={showPassword ? "text" : "password"}
                        value={confirmPassword}
                        onChange={(event) => setConfirmPassword(event.target.value)}
                        placeholder="Re-enter your password"
                        autoComplete="new-password"
                        className="field pl-10"
                        disabled={busy}
                      />
                    </div>
                  </div>

                  <button type="submit" disabled={busy} className="primary-button w-full py-2.5">
                    {busy ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Creating account…
                      </>
                    ) : (
                      <>
                        Create account
                        <ArrowRight className="h-4 w-4" />
                      </>
                    )}
                  </button>
                </form>

                <p className="mt-5 text-center text-sm text-slate-500">
                  Already have an account?{" "}
                  <button
                    type="button"
                    onClick={() => switchMode("signin")}
                    className="font-medium text-brand-600 transition hover:text-brand-700 focus:outline-none focus-visible:underline"
                  >
                    Sign in
                  </button>
                </p>
              </div>
            )}

            {mode === "forgot" && (
              <div className="animate-fade-up">
                {resetSentTo ? (
                  <div>
                    <span className="flex h-11 w-11 items-center justify-center rounded-full bg-teal-50 text-teal-600">
                      <CheckCircle2 className="h-5 w-5" />
                    </span>
                    <h1 className="mt-4 text-2xl font-semibold tracking-[-0.02em] text-slate-950">
                      Check your inbox
                    </h1>
                    <p className="mt-2 text-sm leading-6 text-slate-500">
                      If an account exists for{" "}
                      <strong className="font-medium text-slate-700">{resetSentTo}</strong>,
                      we&apos;ve sent instructions to reset your password.
                    </p>

                    <button
                      type="button"
                      onClick={() => switchMode("signin")}
                      className="primary-button mt-7 w-full py-2.5"
                    >
                      Back to sign in
                      <ArrowRight className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setResetSentTo(null)}
                      className="ghost-button mt-3 w-full py-2.5"
                    >
                      Use a different email
                    </button>
                    <p className="mt-5 text-center text-[11px] leading-5 text-slate-400">
                      Password reset runs in local demo mode.
                    </p>
                  </div>
                ) : (
                  <div>
                    <button
                      type="button"
                      onClick={() => switchMode("signin")}
                      className="mb-6 inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 transition hover:text-slate-800 focus:outline-none focus-visible:underline"
                    >
                      <ArrowLeft className="h-3.5 w-3.5" />
                      Back to sign in
                    </button>

                    <h1 className="text-2xl font-semibold tracking-[-0.02em] text-slate-950">
                      Forgot your password?
                    </h1>
                    <p className="mt-2 text-sm leading-6 text-slate-500">
                      Enter your work email and we&apos;ll send you instructions to reset it.
                    </p>

                    <form className="mt-7 space-y-4" onSubmit={handleForgotSubmit} noValidate>
                      {error && <ErrorAlert message={error} />}

                      <div>
                        <LabelRow htmlFor="forgot-email">Work email</LabelRow>
                        <div className="relative">
                          <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                          <input
                            id="forgot-email"
                            type="email"
                            value={email}
                            onChange={(event) => setEmail(event.target.value)}
                            placeholder="you@company.com"
                            autoComplete="email"
                            className="field pl-10"
                            disabled={busy}
                          />
                        </div>
                      </div>

                      <button type="submit" disabled={busy} className="primary-button w-full py-2.5">
                        {busy ? (
                          <>
                            <Loader2 className="h-4 w-4 animate-spin" />
                            Sending…
                          </>
                        ) : (
                          <>
                            Send reset link
                            <ArrowRight className="h-4 w-4" />
                          </>
                        )}
                      </button>
                    </form>

                    <p className="mt-5 text-center text-sm text-slate-500">
                      Remembered your password?{" "}
                      <button
                        type="button"
                        onClick={() => switchMode("signin")}
                        className="font-medium text-brand-600 transition hover:text-brand-700 focus:outline-none focus-visible:underline"
                      >
                        Sign in
                      </button>
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
