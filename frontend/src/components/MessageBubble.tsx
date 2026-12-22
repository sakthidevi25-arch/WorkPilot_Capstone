import { useState } from "react";
import {
  ArrowUpRight,
  Bot,
  Check,
  Copy,
  Download,
  FileCode2,
  FileText,
  FlaskConical,
  GitBranch,
  Loader2,
  Sparkles,
  User,
} from "lucide-react";
import type { ChatMessage } from "../types";
import { api, getErrorMessage } from "../lib/api";
import { copyText } from "../lib/clipboard";
import { formatClock } from "../lib/format";
import { cn, docxFilename, downloadBlob, downloadText, modeLabel, slugify } from "../lib/utils";
import Markdown from "./Markdown";
import ToolRuns from "./ToolRuns";
import Citations from "./Citations";

interface MessageBubbleProps {
  message: ChatMessage;
  isLast: boolean;
  onFollowup: (prompt: string) => void;
  onOpenGitHubProposal: (proposalId: string) => void;
}

const ATTACHMENT_LABELS: Record<string, string> = {
  temporary: "This conversation",
  project: "Project Documents",
  github: "GitHub + Project Documents",
};

export default function MessageBubble({
  message,
  isLast,
  onFollowup,
  onOpenGitHubProposal,
}: MessageBubbleProps) {
  const [copied, setCopied] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const isUser = message.role === "user";
  const executions = message.metadata?.tool_executions ?? [];
  const citations = message.metadata?.citations ?? [];
  const attachments = message.metadata?.attachments ?? [];
  const warnings = message.metadata?.warnings ?? [];
  const followups = message.metadata?.followups ?? [];
  const githubProposal = message.metadata?.github_proposal;
  const isDocument =
    ["documentation", "reports"].includes(message.metadata?.intent ?? "") ||
    executions.some((execution) =>
      ["generate_documentation", "generate_engineering_report"].includes(execution.tool),
    );
  const documentFilename =
    message.metadata?.filename ??
    (isDocument
      ? `${slugify(message.metadata?.intent || modeLabel(message.task_mode))}.md`
      : null);
  const errorText =
    message.metadata?.error === "stopped"
      ? "Generation stopped before the response completed."
      : message.metadata?.error;

  const handleCopy = async () => {
    const ok = await copyText(message.content);
    if (ok) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    }
  };

  const handleDownloadMarkdown = () => {
    if (!documentFilename) return;
    downloadText(documentFilename, message.content);
  };

  const handleDownloadWord = async () => {
    if (!documentFilename || exporting) return;
    setExporting(true);
    setDownloadError(null);
    try {
      const blob = await api.exportDocx({
        markdown: message.content,
        filename: documentFilename,
      });
      downloadBlob(docxFilename(documentFilename), blob);
    } catch (error) {
      setDownloadError(getErrorMessage(error));
    } finally {
      setExporting(false);
    }
  };

  return (
    <article
      className={cn("flex animate-fade-up gap-3 sm:gap-4", isUser && "flex-row-reverse")}
      data-testid={`message-${isUser ? "user" : "assistant"}`}
    >
      <div
        className={cn(
          "mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border shadow-sm",
          isUser
                ? "border-slate-200 bg-blue-50 text-blue-700"
                : "border-slate-200 bg-[#FBF9FF] text-blue-700",
        )}
        aria-hidden="true"
      >
        {isUser ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </div>

      <div className={cn("min-w-0 flex-1", isUser && "flex flex-col items-end")}>
        <header className={cn("flex flex-wrap items-center gap-2", isUser && "justify-end")}>
          <span className="text-xs font-semibold text-[#28243D]">{isUser ? "You" : "TechPilot"}</span>
          {!isUser && message.task_mode && (
            <span className="rounded-full border border-[#E5E0F5] bg-[#F6F4FC] px-1.5 py-0.5 text-[10px] font-medium text-[#77738D]">
              {modeLabel(message.task_mode)}
            </span>
          )}
          {!isUser && message.metadata?.demo_mode && (
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700">
              <FlaskConical className="h-2.5 w-2.5" />
              Demo
            </span>
          )}
          {message.pending && <Sparkles className="h-3 w-3 animate-pulse text-brand-500" />}
          {message.created_at && (
            <time className="text-[10px] text-[#9b97b5]" dateTime={message.created_at}>
              {formatClock(message.created_at)}
            </time>
          )}
        </header>

        <div className={cn("mt-1.5 w-full", isUser && "flex justify-end")}>
          <div
            className={cn(
              "min-w-0",
              isUser
                ? "max-w-[88%] rounded-[10px] rounded-tr-md border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-slate-900 shadow-sm"
                : "w-full text-[#28243D]",
              message.pending && "opacity-80",
            )}
          >
            {isUser ? (
              <div>
                <p className="whitespace-pre-wrap break-words leading-6">{message.content}</p>
                {attachments.length > 0 && (
                  <div className="mt-2 space-y-1 border-t border-[#d7d0f3] pt-2">
                    {attachments.map((attachment) => (
                      <div
                        key={attachment.id}
                        className="flex items-center gap-1.5 text-[10px] text-[#4b4763]"
                      >
                        <FileText className="h-3 w-3 shrink-0 text-brand-500" />
                        <span className="truncate font-medium">{attachment.filename}</span>
                        <span className="shrink-0 text-[#77738D]">
                          {ATTACHMENT_LABELS[attachment.destination] ?? attachment.destination}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <Markdown content={message.content} />
            )}
          </div>
        </div>

        {errorText && (
          <div className="mt-2 w-full rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {errorText}
          </div>
        )}

        {!isUser && warnings.length > 0 && (
          <div className="mt-2 w-full space-y-1.5">
            {warnings.map((warning, index) => (
              <div
                key={`${warning}-${index}`}
                className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-800"
              >
                {warning}
              </div>
            ))}
          </div>
        )}

        {!isUser && githubProposal && (
          <div className="mt-3 rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] p-4 shadow-[0_12px_30px_-24px_rgba(115,87,232,0.45)]">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-brand-700">
                  <FileCode2 className="h-3 w-3" />
                  {githubProposal.is_new_file ? "New GitHub file proposal" : "GitHub file proposal"}
                </p>
                <p className="mt-1 truncate text-sm font-semibold text-[#28243D]" title={githubProposal.file_path}>
                  {githubProposal.file_path}
                </p>
                <p className="mt-0.5 flex flex-wrap items-center gap-2 text-[10px] text-[#77738D]">
                  <span className="inline-flex items-center gap-1">
                    <GitBranch className="h-3 w-3" />
                    {githubProposal.repo_full_name}@{githubProposal.base_branch}
                  </span>
                  <span className="text-emerald-700">+{githubProposal.added_lines}</span>
                  <span className="text-rose-600">-{githubProposal.removed_lines}</span>
                  <span className="rounded-full border border-[#E5E0F5] bg-[#F8F7FF] px-1.5 py-0.5 font-medium text-[#4b4763]">
                    {githubProposal.status}
                  </span>
                </p>
                {githubProposal.explanation && (
                  <p className="mt-2 line-clamp-2 text-xs leading-5 text-[#4b4763]">
                    {githubProposal.explanation}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => onOpenGitHubProposal(githubProposal.id)}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-brand-600 px-3 py-2 text-[11px] font-semibold text-white transition hover:bg-brand-500"
              >
                {githubProposal.status === "committed" ? "View commit" : "Review & approve"}
                <ArrowUpRight className="h-3 w-3" />
              </button>
            </div>
            <p className="mt-3 border-t border-[#F0EDFF] pt-2 text-[10px] text-[#77738D]">
              Nothing is committed until you approve this proposal.
            </p>
          </div>
        )}

        {!isUser && <ToolRuns executions={executions} />}
        {!isUser && <Citations citations={citations} />}

        {!isUser && (
          <footer className="mt-3 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-transparent px-2 py-1 text-[11px] text-[#77738D] transition hover:border-[#E5E0F5] hover:bg-[#FBF9FF] hover:text-[#28243D]"
              aria-label="Copy message"
            >
              {copied ? <Check className="h-3 w-3 text-teal-500" /> : <Copy className="h-3 w-3" />}
              {copied ? "Copied" : "Copy"}
            </button>
            {documentFilename && (
              <>
                <button
                  type="button"
                  onClick={() => void handleDownloadWord()}
                  disabled={exporting}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-transparent px-2 py-1 text-[11px] text-[#77738D] transition hover:border-[#E5E0F5] hover:bg-[#F8F7FF] hover:text-[#28243D] disabled:opacity-60"
                >
                  {exporting ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <FileText className="h-3 w-3" />
                  )}
                  {exporting ? "Converting…" : "Download Word"}
                </button>
                <button
                  type="button"
                  onClick={handleDownloadMarkdown}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-transparent px-2 py-1 text-[11px] text-[#77738D] transition hover:border-[#E5E0F5] hover:bg-[#F8F7FF] hover:text-[#28243D]"
                >
                  <Download className="h-3 w-3" />
                  Markdown
                </button>
              </>
            )}
          </footer>
        )}

        {downloadError && (
          <div className="mt-2 w-full rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {downloadError}
          </div>
        )}

        {!isUser && isLast && followups.length > 0 && !message.pending && (
          <div className="mt-3">
            <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#77738D]">
              Suggested follow-ups
            </p>
            <div className="flex flex-wrap gap-2">
              {followups.map((followup) => (
                <button
                  key={followup}
                  type="button"
                  onClick={() => onFollowup(followup)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#E5E0F5] bg-[#FBF9FF] px-3 py-1.5 text-xs text-[#4b4763] transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700"
                >
                  {followup}
                  <ArrowUpRight className="h-3 w-3 opacity-60" />
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </article>
  );
}
