import { BookOpenCheck, ShieldCheck, Sparkles, Zap } from "lucide-react";

interface WelcomeScreenProps {
  userName?: string | null;
}

export default function WelcomeScreen({ userName }: WelcomeScreenProps) {
  const firstName = userName?.trim().split(/\s+/)[0];

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col justify-center px-4 py-8 sm:px-8 sm:py-12">
      <div className="animate-fade-up text-left">
        <div className="mb-5 flex h-11 w-11 items-center justify-center rounded-[10px] bg-brand-500 shadow-sm">
          <Sparkles className="h-5 w-5 text-white" />
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-[11px] font-semibold text-blue-700">
          <Sparkles className="h-3 w-3" />
          AI Engineering Partner
        </span>
        <h1 className="mt-4 max-w-2xl text-3xl font-semibold tracking-[-0.03em] text-slate-950 sm:text-4xl">
          Welcome{firstName ? `, ${firstName}` : " back"}.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-500">
          Your AI engineering partner for code, documentation, testing, and troubleshooting.
        </p>
      </div>

      <div className="mt-8 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-[11px] text-[#77738D]">
        <span className="inline-flex items-center gap-1.5">
          <BookOpenCheck className="h-3.5 w-3.5 text-brand-500" />
          Citations for every document answer
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Zap className="h-3.5 w-3.5 text-amber-500" />
          Tools run deterministically
        </span>
        <span className="inline-flex items-center gap-1.5">
          <ShieldCheck className="h-3.5 w-3.5 text-teal-500" />
          Demo-safe by default
        </span>
      </div>
    </div>
  );
}
