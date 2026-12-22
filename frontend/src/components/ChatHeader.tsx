import {
  BookOpenCheck,
  ClipboardList,
  FlaskConical,
  Github,
  Home,
  Loader2,
  LogOut,
  Menu,
  Settings,
  Sparkles,
  WifiOff,
} from "lucide-react";
import type { ConversationSummary, HealthResponse, TaskMode } from "../types";
import { MODE_MAP } from "../lib/constants";
import { cn } from "../lib/utils";

interface ChatHeaderProps {
  health: HealthResponse | null;
  healthError: string | null;
  mode: TaskMode;
  conversation: ConversationSummary | null;
  docCount: number | null;
  onOpenSidebar: () => void;
  onOpenKnowledge: () => void;
  onOpenGitHubCode: () => void;
  onOpenSettings: () => void;
  onHome: () => void;
  onSignOut: () => void;
  onGenerateReport: () => void;
  reportLoading: boolean;
  canGenerateReport: boolean;
}

export default function ChatHeader({
  health,
  healthError,
  mode,
  conversation,
  docCount,
  onOpenSidebar,
  onOpenKnowledge,
  onOpenGitHubCode,
  onOpenSettings,
  onHome,
  onSignOut,
  onGenerateReport,
  reportLoading,
  canGenerateReport,
}: ChatHeaderProps) {
  const modeInfo = MODE_MAP[mode];
  const ModeIcon = modeInfo.icon;
  const offline = Boolean(healthError) || !health;
  const demo = health?.demo_mode ?? false;

  return (
    <header className="sticky top-0 z-20 border-b border-[#E5E0F5] bg-[#FAF8FF]/95 backdrop-blur-xl">
      <div className="flex h-16 items-center gap-3 px-3 sm:px-5">
        <button
          type="button"
          className="icon-button lg:hidden"
          onClick={onOpenSidebar}
          aria-label="Open navigation"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] border border-blue-200 bg-blue-50 text-blue-700">
          <ModeIcon className="h-4 w-4" />
        </div>

        <div className="min-w-0 flex-1">
          <h2 className="flex items-center gap-2 truncate text-sm font-semibold text-slate-900">
            {conversation?.title ?? modeInfo.label}
            {conversation && (
                <span className="hidden rounded-full border border-slate-200 bg-[#F3F0FF] px-1.5 py-0.5 text-[10px] font-normal text-slate-500 sm:inline">
                {conversation.message_count} messages
              </span>
            )}
          </h2>
          <p className="truncate text-[11px] text-slate-500">
            {conversation
              ? `${conversation.workspace} · ${modeInfo.label}`
              : modeInfo.description}
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <span
            className={cn(
              "hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-medium sm:inline-flex",
              offline
                ? "border-rose-200 bg-rose-50 text-rose-600"
                : demo
                  ? "border-amber-200 bg-amber-50 text-amber-700"
                  : "border-teal-200 bg-teal-50 text-teal-700",
            )}
            title={
              offline
                ? healthError ?? "Backend unavailable"
                : demo
                  ? "Demo mode: deterministic responses without a Gemini key"
                  : "Live mode: Gemini is configured"
            }
          >
            {offline ? (
              <WifiOff className="h-3 w-3" />
            ) : demo ? (
              <FlaskConical className="h-3 w-3" />
            ) : (
              <Sparkles className="h-3 w-3" />
            )}
            {offline ? "Offline" : demo ? "Demo mode" : "Live"}
          </span>

          {mode === "code_assistant" && (
            <button
              type="button"
              onClick={onOpenGitHubCode}
              className="ghost-button px-2.5 py-2"
              title="Browse GitHub files and review AI code changes"
            >
              <Github className="h-4 w-4" />
              <span className="hidden md:inline">GitHub code</span>
            </button>
          )}

          <button
            type="button"
            onClick={onOpenKnowledge}
            className="ghost-button px-2.5 py-2"
            title="Knowledge base"
          >
            <BookOpenCheck className="h-4 w-4" />
            <span className="hidden md:inline">Knowledge</span>
            {docCount !== null && docCount > 0 && (
              <span className="rounded-full bg-brand-100 px-1.5 py-0.5 text-[10px] font-semibold text-brand-700">
                {docCount}
              </span>
            )}
          </button>

          {canGenerateReport && (
            <button
              type="button"
              onClick={onGenerateReport}
              disabled={reportLoading}
              className="ghost-button px-2.5 py-2"
              title="Generate an engineering report from this conversation"
            >
              {reportLoading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <ClipboardList className="h-4 w-4" />
              )}
              <span className="hidden md:inline">{reportLoading ? "Generating…" : "Report"}</span>
            </button>
          )}

          <button
            type="button"
            onClick={onOpenSettings}
            className="icon-button hidden sm:inline-flex"
            aria-label="Open settings"
            title="Settings"
          >
            <Settings className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={onHome}
            className="icon-button"
            aria-label="Home"
            title="Home"
          >
            <Home className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={onSignOut}
            className="icon-button"
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </header>
  );
}
