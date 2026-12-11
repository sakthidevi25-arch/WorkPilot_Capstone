import { ArrowUpRight, BookOpenCheck, ShieldCheck, Sparkles, Zap } from "lucide-react";
import { WELCOME_CARDS, type WelcomeCard } from "../lib/constants";

interface WelcomeScreenProps {
  onSelectCard: (card: WelcomeCard) => void;
}

export default function WelcomeScreen({ onSelectCard }: WelcomeScreenProps) {
  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col justify-center px-4 py-8 sm:px-8 sm:py-12">
      <div className="animate-fade-up text-left">
        <div className="mb-5 flex h-11 w-11 items-center justify-center rounded-[10px] bg-blue-600 shadow-sm">
          <Sparkles className="h-5 w-5 text-white" />
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-[11px] font-semibold text-blue-700">
          <Sparkles className="h-3 w-3" />
          AI Engineering Partner
        </span>
        <h1 className="mt-4 max-w-2xl text-3xl font-semibold tracking-[-0.03em] text-slate-950 sm:text-4xl">
          What can I help you build today?
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-500">
          Your AI engineering partner for code, documentation, testing, and troubleshooting.
        </p>
      </div>

      <div className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {WELCOME_CARDS.map((card, index) => {
          const Icon = card.icon;
          return (
            <button
              key={card.title}
              type="button"
              onClick={() => onSelectCard(card)}
              className="group animate-fade-up rounded-[10px] border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-blue-300 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/40"
              style={{ animationDelay: `${index * 45}ms` }}
            >
              <div
                 className={`flex h-10 w-10 items-center justify-center rounded-[10px] ${card.gradient}`}
              >
                <Icon className="h-5 w-5" />
              </div>
              <div className="mt-3 flex items-start justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-900">{card.title}</h2>
                <ArrowUpRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#9b97b5] transition group-hover:text-brand-600" />
              </div>
               <p className="mt-1 text-xs leading-5 text-slate-500">{card.description}</p>
            </button>
          );
        })}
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
