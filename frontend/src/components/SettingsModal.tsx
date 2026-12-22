import { useEffect, useState } from "react";
import {
  Check,
  Copy,
  Database,
  FlaskConical,
  Github,
  Keyboard,
  RefreshCw,
  Server,
  Sparkles,
  Terminal,
  Wrench,
} from "lucide-react";
import type { HealthResponse, ToolInfo } from "../types";
import { API_BASE_URL } from "../lib/api";
import { copyText } from "../lib/clipboard";
import { TOOL_LABELS } from "../lib/constants";
import { cn } from "../lib/utils";
import GitHubIntegrationSettings from "./GitHubIntegrationSettings";
import Modal from "./Modal";
import type { ToastKind } from "./Toast";

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
  health: HealthResponse | null;
  healthError: string | null;
  tools: ToolInfo[];
  onRefreshHealth: () => void;
  isAdmin?: boolean;
  initialProjectId?: string | null;
  onNotify?: (kind: ToastKind, message: string) => void;
}

const envSnippet = `# Copy the template, then set your Gemini key
Copy-Item .env.example backend\\.env
# Edit backend\\.env and set:
GEMINI_API_KEY=your-key-here
LLM_MODE=live

# Restart the backend from the repository root:
cd backend
.\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload --port 8000`;

export default function SettingsModal({
  open,
  onClose,
  health,
  healthError,
  tools,
  onRefreshHealth,
  isAdmin = false,
  initialProjectId,
  onNotify,
}: SettingsModalProps) {
  const [copied, setCopied] = useState<"endpoint" | "env" | null>(null);
  const [tab, setTab] = useState<"general" | "github">("general");

  useEffect(() => {
    if (!open) setTab("general");
  }, [open]);

  const handleCopy = async (kind: "endpoint" | "env", text: string) => {
    if (await copyText(text)) {
      setCopied(kind);
      window.setTimeout(() => setCopied(null), 1600);
    }
  };

  const demo = health?.demo_mode ?? true;

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Settings"
      description={
        tab === "github"
          ? "Admin-only GitHub repository connection and validation."
          : "Runtime configuration, connection status and available tools."
      }
      widthClass={tab === "github" ? "max-w-3xl" : "max-w-2xl"}
      footer={
        <button type="button" onClick={onClose} className="primary-button px-4 py-2 text-xs">
          Done
        </button>
      }
    >
      <div className="space-y-5">
        <div className="flex gap-1 rounded-xl border border-[#E5E0F5] bg-[#F8F7FF] p-1">
          <button
            type="button"
            onClick={() => setTab("general")}
            className={cn(
              "flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-[11px] font-medium transition",
              tab === "general"
                ? "bg-[#FBF9FF] text-[#28243D] shadow-sm"
                : "text-[#77738D] hover:text-[#28243D]",
            )}
          >
            <Server className="h-3.5 w-3.5" />
            General
          </button>
          {isAdmin && (
            <button
              type="button"
              onClick={() => setTab("github")}
              className={cn(
                "flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-[11px] font-medium transition",
                tab === "github"
                  ? "bg-[#FBF9FF] text-[#28243D] shadow-sm"
                  : "text-[#77738D] hover:text-[#28243D]",
              )}
            >
              <Github className="h-3.5 w-3.5" />
              GitHub Integration
            </button>
          )}
        </div>

        {tab === "general" ? (
          <>
        <section>
          <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#77738D]">
            <Server className="h-3.5 w-3.5" />
            Connection
          </h3>
          <div className="rounded-xl border border-[#E5E0F5] bg-[#F8F7FF] p-3">
            <div className="flex items-center justify-between gap-3">
              <div className="flex min-w-0 items-center gap-2">
                <span
                  className={cn(
                    "h-2 w-2 shrink-0 rounded-full",
                    healthError || !health
                      ? "bg-rose-500"
                      : demo
                        ? "bg-amber-500"
                        : "bg-teal-500",
                  )}
                />
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-[#28243D]">
                    {healthError
                      ? "Backend unreachable"
                      : health
                        ? `${health.app} v${health.version}`
                        : "Checking connection…"}
                  </p>
                  <p className="truncate text-[11px] text-[#77738D]">
                    {healthError || (health ? `${health.environment} · ${health.llm_mode} mode` : API_BASE_URL)}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onRefreshHealth}
                className="ghost-button px-2 py-1.5 text-[11px]"
                disabled={!health && !healthError}
              >
                <RefreshCw className="h-3 w-3" />
                Refresh
              </button>
            </div>

            <div className="mt-3 flex items-center gap-2 rounded-lg border border-[#E5E0F5] bg-[#FBF9FF] px-2.5 py-2">
              <code className="min-w-0 flex-1 truncate text-[11px] text-[#4b4763]">
                {API_BASE_URL}
              </code>
              <button
                type="button"
                onClick={() => void handleCopy("endpoint", API_BASE_URL)}
                className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[10px] text-[#77738D] hover:bg-[#F6F4FC] hover:text-[#28243D]"
              >
                {copied === "endpoint" ? (
                  <Check className="h-3 w-3 text-teal-600" />
                ) : (
                  <Copy className="h-3 w-3" />
                )}
                {copied === "endpoint" ? "Copied" : "Copy"}
              </button>
            </div>

            {health && (
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[11px]">
                <div>
                  <dt className="text-[#9b97b5]">LLM mode</dt>
                  <dd className="mt-0.5 flex items-center gap-1 font-medium text-[#28243D]">
                    {demo ? (
                      <FlaskConical className="h-3 w-3 text-amber-500" />
                    ) : (
                      <Sparkles className="h-3 w-3 text-teal-500" />
                    )}
                    {health.llm_mode}
                    {!health.llm_configured && " (no key)"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[#9b97b5]">Database</dt>
                  <dd className="mt-0.5 truncate font-medium text-[#28243D]" title={health.database}>
                    {health.database}
                  </dd>
                </div>
                <div>
                  <dt className="text-[#9b97b5]">Vector store</dt>
                  <dd className="mt-0.5 truncate font-medium text-[#28243D]" title={health.vector_store}>
                    {health.vector_store}
                  </dd>
                </div>
                <div>
                  <dt className="text-[#9b97b5]">Status</dt>
                  <dd className="mt-0.5 font-medium text-[#28243D]">{health.status}</dd>
                </div>
              </dl>
            )}
          </div>
        </section>

        {demo && (
          <section className="rounded-xl border border-amber-200 bg-amber-50 p-3">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-amber-900">
              <FlaskConical className="h-3.5 w-3.5" />
              Demo mode is active
            </h3>
            <p className="mt-1.5 text-[11px] leading-5 text-amber-800/80">
              No Gemini key is configured, so responses and tool runs use deterministic local logic
              and hash embeddings. Every demo response is labelled. Add a key to enable Gemini
              reasoning and semantic retrieval.
            </p>
            <div className="relative mt-2.5">
              <pre className="overflow-x-auto rounded-lg border border-amber-200 bg-[#FBF9FF] p-3 pr-10 text-[10.5px] leading-5 text-[#4b4763]">
                <code>{envSnippet}</code>
              </pre>
              <button
                type="button"
                onClick={() => void handleCopy("env", envSnippet)}
                className="absolute right-2 top-2 inline-flex items-center gap-1 rounded-md border border-[#E5E0F5] bg-[#FBF9FF] px-1.5 py-1 text-[10px] text-[#77738D] hover:text-[#28243D]"
              >
                {copied === "env" ? (
                  <Check className="h-3 w-3 text-teal-600" />
                ) : (
                  <Copy className="h-3 w-3" />
                )}
              </button>
            </div>
          </section>
        )}

        <section>
          <div className="mb-2 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#77738D]">
              <Wrench className="h-3.5 w-3.5" />
              Registered tools
            </h3>
            <span className="text-[10px] text-[#9b97b5]">{tools.length} available</span>
          </div>
          {tools.length === 0 ? (
            <p className="rounded-xl border border-[#E5E0F5] bg-[#F8F7FF] px-3 py-4 text-center text-[11px] text-[#77738D]">
              Tool metadata is unavailable while the backend is offline.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {tools.map((tool) => (
                <li
                  key={tool.name}
                  className="rounded-lg border border-[#E5E0F5] bg-[#FBF9FF] px-3 py-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[11px] font-medium text-[#28243D]">
                      {TOOL_LABELS[tool.name] ?? tool.name}
                    </p>
                    <span
                      className={cn(
                        "shrink-0 rounded-full px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide",
                        tool.available
                          ? "bg-teal-50 text-teal-700"
                          : "bg-rose-50 text-rose-600",
                      )}
                    >
                      {tool.available ? "ready" : "unavailable"}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[10.5px] leading-4 text-[#77738D]">{tool.description}</p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section>
          <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#77738D]">
            <Keyboard className="h-3.5 w-3.5" />
            Shortcuts
          </h3>
          <div className="grid gap-1.5 text-[11px] text-[#4b4763] sm:grid-cols-2">
            <p className="flex items-center justify-between rounded-lg bg-[#F8F7FF] px-2.5 py-1.5">
              Send message
              <kbd className="rounded border border-[#E5E0F5] bg-[#FBF9FF] px-1.5 py-0.5 text-[10px]">
                Enter
              </kbd>
            </p>
            <p className="flex items-center justify-between rounded-lg bg-[#F8F7FF] px-2.5 py-1.5">
              New line
              <kbd className="rounded border border-[#E5E0F5] bg-[#FBF9FF] px-1.5 py-0.5 text-[10px]">
                Shift + Enter
              </kbd>
            </p>
            <p className="flex items-center justify-between rounded-lg bg-[#F8F7FF] px-2.5 py-1.5">
              Close dialogs
              <kbd className="rounded border border-[#E5E0F5] bg-[#FBF9FF] px-1.5 py-0.5 text-[10px]">
                Esc
              </kbd>
            </p>
            <p className="flex items-center justify-between rounded-lg bg-[#F8F7FF] px-2.5 py-1.5">
              Stop generation
              <span className="inline-flex items-center gap-1 text-[10px]">
                <Terminal className="h-2.5 w-2.5" /> Stop button
              </span>
            </p>
          </div>
        </section>

        <section className="rounded-xl border border-[#E5E0F5] bg-[#F8F7FF] px-3 py-2.5">
          <p className="flex items-center gap-1.5 text-[11px] text-[#4b4763]">
            <Database className="h-3 w-3 text-[#9b97b5]" />
            Conversations, documents and reports stay local to this machine.
          </p>
          <p className="mt-1 text-[10px] text-[#9b97b5]">
            TechPilot AI A� local-first engineering assistant A� verify all generated output.
          </p>
        </section>
          </>
        ) : (
          <GitHubIntegrationSettings
            initialProjectId={initialProjectId}
            onNotify={onNotify ?? (() => undefined)}
          />
        )}
      </div>
    </Modal>
  );
}
