import { useEffect, useRef, type ChangeEvent, type KeyboardEvent } from "react";
import {
  AlertCircle,
  ArrowUp,
  BookOpenCheck,
  CheckCircle2,
  Code2,
  Database,
  FileText,
  Github,
  Loader2,
  MessageSquare,
  Paperclip,
  Square,
  X,
} from "lucide-react";
import type {
  AttachmentDestination,
  ChatAttachmentInfo,
  ChatAttachmentOptions,
  TaskMode,
} from "../types";
import {
  CODE_FILE_EXTENSIONS,
  DOCUMENT_FILE_EXTENSIONS,
  MODE_PLACEHOLDERS,
  TASK_MODES,
} from "../lib/constants";
import { formatBytes } from "../lib/format";
import { cn } from "../lib/utils";
import ChatAttachmentPanel from "./ChatAttachmentPanel";

interface ChatComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  sending: boolean;
  mode: TaskMode;
  onModeChange: (mode: TaskMode) => void;
  onAttachCodeFile: (file: File) => void;
  onAttachDocument: (file: File) => void;
  onConfirmAttachment: (destination: AttachmentDestination) => void;
  onCancelAttachment: () => void;
  onRemoveAttachment: (attachmentId: string) => void;
  attachments: ChatAttachmentInfo[];
  attachmentOptions: ChatAttachmentOptions | null;
  pendingAttachment: File | null;
  attachmentUploading: boolean;
  attachmentError: string | null;
  onOpenKnowledge: () => void;
  onConfigureGitHub?: () => void;
  draftVersion: number;
}

const DESTINATION_LABELS: Record<AttachmentDestination, string> = {
  temporary: "This conversation",
  project: "Project Documents",
  github: "GitHub + Project Documents",
};

function AttachmentStatus({ attachment }: { attachment: ChatAttachmentInfo }) {
  if (attachment.status === "failed") {
    return (
      <span className="inline-flex items-center gap-1 text-rose-600">
        <AlertCircle className="h-3 w-3" /> Failed
      </span>
    );
  }
  if (attachment.destination === "github" && attachment.github_error) {
    return (
      <span className="inline-flex items-center gap-1 text-amber-700">
        <AlertCircle className="h-3 w-3" /> Indexed · GitHub failed
      </span>
    );
  }
  if (attachment.destination === "github") {
    return (
      <span className="inline-flex items-center gap-1 text-teal-700">
        <CheckCircle2 className="h-3 w-3" /> GitHub saved & indexed
      </span>
    );
  }
  if (attachment.destination === "project") {
    return (
      <span className="inline-flex items-center gap-1 text-teal-700">
        <CheckCircle2 className="h-3 w-3" /> Indexed in Project Documents
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-brand-600">
      <CheckCircle2 className="h-3 w-3" /> Ready · temporary
    </span>
  );
}

export default function ChatComposer({
  value,
  onChange,
  onSend,
  onStop,
  sending,
  mode,
  onModeChange,
  onAttachCodeFile,
  onAttachDocument,
  onConfirmAttachment,
  onCancelAttachment,
  onRemoveAttachment,
  attachments,
  attachmentOptions,
  pendingAttachment,
  attachmentUploading,
  attachmentError,
  onOpenKnowledge,
  onConfigureGitHub,
  draftVersion,
}: ChatComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const documentInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const element = textareaRef.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, 220)}px`;
  }, [value]);

  useEffect(() => {
    if (draftVersion > 0) textareaRef.current?.focus();
  }, [draftVersion]);

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      if (!sending) onSend();
    }
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) onAttachCodeFile(file);
    event.target.value = "";
  };

  const handleDocumentChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) onAttachDocument(file);
    event.target.value = "";
  };

  const canSend =
    !sending && value.trim().length > 0 && !pendingAttachment && !attachmentUploading;
  const isLong = value.length > 20_000;

  return (
    <div className="shrink-0 border-t border-[#E5E0F5] bg-[#FAF8FF] px-3 pb-3 pt-2.5 sm:px-5 sm:pb-4">
      <div className="mx-auto w-full max-w-4xl">
        <div className="rounded-[10px] border border-[#E5E0F5] bg-[#FBF9FF] p-2 shadow-sm transition focus-within:border-blue-400 focus-within:ring-2 focus-within:ring-blue-500/10">
          <div className="flex items-center justify-between gap-2 px-1 pb-1">
            <label className="sr-only" htmlFor="composer-mode">
              Task mode
            </label>
            <select
              id="composer-mode"
              value={mode}
              onChange={(event) => onModeChange(event.target.value as TaskMode)}
              className="max-w-[190px] cursor-pointer appearance-none rounded-lg border border-slate-200 bg-[#F3F0FF] px-2 py-1 text-[11px] font-medium text-slate-600 outline-none transition hover:bg-blue-50 focus:border-blue-400"
            >
              {TASK_MODES.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => documentInputRef.current?.click()}
                disabled={attachmentUploading}
                className="inline-flex items-center gap-1 rounded-lg px-1.5 py-1 text-[11px] text-[#77738D] transition hover:bg-[#F6F4FC] hover:text-[#28243D] disabled:opacity-40"
                title="Attach a document or code file to this chat"
              >
                <Paperclip className="h-3 w-3" />
                <span className="hidden sm:inline">Attach</span>
              </button>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-1 rounded-lg px-1.5 py-1 text-[11px] text-[#77738D] transition hover:bg-[#F6F4FC] hover:text-[#28243D]"
                title="Insert a code file into the prompt as text"
              >
                <Code2 className="h-3 w-3" />
                <span className="hidden sm:inline">Code</span>
              </button>
              <button
                type="button"
                onClick={onOpenKnowledge}
                className="inline-flex items-center gap-1 rounded-lg px-1.5 py-1 text-[11px] text-[#77738D] transition hover:bg-[#F6F4FC] hover:text-[#28243D]"
                title="Open Project Documents"
              >
                <BookOpenCheck className="h-3 w-3" />
                <span className="hidden sm:inline">Docs</span>
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept={CODE_FILE_EXTENSIONS.join(",")}
                className="hidden"
                onChange={handleFileChange}
                aria-label="Attach code file"
              />
              <input
                ref={documentInputRef}
                type="file"
                accept={[...DOCUMENT_FILE_EXTENSIONS, ...CODE_FILE_EXTENSIONS].join(",")}
                className="hidden"
                onChange={handleDocumentChange}
                aria-label="Attach document"
              />
            </div>
          </div>

          {(attachments.length > 0 || pendingAttachment) && (
            <div className="px-1 pb-1 pt-1">
              {pendingAttachment && (
                <ChatAttachmentPanel
                  file={pendingAttachment}
                  options={attachmentOptions}
                  uploading={attachmentUploading}
                  error={attachmentError}
                  onConfirm={onConfirmAttachment}
                  onCancel={onCancelAttachment}
                  onConfigureGitHub={onConfigureGitHub}
                />
              )}

              {attachments.length > 0 && (
                <div className="mb-1.5 space-y-1">
                  {attachments.map((attachment) => {
                    const Icon =
                      attachment.destination === "github"
                        ? Github
                        : attachment.destination === "project"
                          ? Database
                          : MessageSquare;
                    return (
                      <div
                        key={attachment.id}
                        className={cn(
                          "flex items-start gap-2 rounded-xl border px-2.5 py-1.5",
                          attachment.status === "failed"
                            ? "border-rose-200 bg-rose-50"
                            : "border-[#E5E0F5] bg-[#FBFAFF]",
                        )}
                        title={attachment.message || undefined}
                      >
                        <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-500" />
                        <div className="min-w-0 flex-1">
                          <p className="flex items-center gap-1.5 text-[11px] font-medium text-[#28243D]">
                            <FileText className="h-3 w-3 shrink-0 text-[#9b97b5]" />
                            <span className="truncate">{attachment.filename}</span>
                            <span className="shrink-0 font-normal text-[#9b97b5]">
                              {formatBytes(attachment.size_bytes)}
                            </span>
                          </p>
                          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[10px] text-[#77738D]">
                            <span>{DESTINATION_LABELS[attachment.destination]}</span>
                            <span>·</span>
                            <AttachmentStatus attachment={attachment} />
                          </p>
                          {(attachment.error_message || attachment.github_error) && (
                            <p className="mt-0.5 text-[10px] leading-4 text-rose-600">
                              {attachment.error_message || attachment.github_error}
                            </p>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => onRemoveAttachment(attachment.id)}
                          className="rounded-md p-0.5 text-[#9b97b5] transition hover:bg-[#FBF9FF] hover:text-[#28243D]"
                          aria-label={`Remove ${attachment.filename}`}
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          <textarea
            ref={textareaRef}
            value={value}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            placeholder={MODE_PLACEHOLDERS[mode]}
            className="max-h-[220px] min-h-[46px] w-full resize-none bg-transparent px-2 py-2 text-sm leading-6 text-[#28243D] outline-none placeholder:text-[#9b97b5]"
            aria-label="Message"
          />

          <div className="flex items-end justify-between gap-3 px-1 pt-1">
            <div className="min-w-0 text-[10px] leading-4 text-[#9b97b5]">
              {pendingAttachment ? (
                <span className="text-amber-700">
                  Confirm or cancel the attachment before sending your message.
                </span>
              ) : attachmentUploading ? (
                <span className="text-brand-600">Processing attachment…</span>
              ) : (
                <>
                  <span className="hidden sm:inline">Enter to send · Shift+Enter for a new line</span>
                  <span className="sm:hidden">Enter to send</span>
                  {value.length > 0 && (
                    <span className={cn("ml-2", isLong ? "text-amber-600" : "text-[#9b97b5]")}>
                      {value.length.toLocaleString()} chars
                    </span>
                  )}
                </>
              )}
            </div>

            {sending ? (
              <button
                type="button"
                onClick={onStop}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3 text-xs font-semibold text-rose-600 transition hover:bg-rose-100"
              >
                <Square className="h-3 w-3 fill-current" />
                Stop
              </button>
            ) : (
              <button
                type="button"
                onClick={onSend}
                disabled={!canSend}
                className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500 text-white shadow-[0_18px_40px_-24px_rgba(115,87,232,0.9)] transition hover:bg-brand-400 disabled:cursor-not-allowed disabled:opacity-40"
                aria-label="Send message"
              >
                {sending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <ArrowUp className="h-4 w-4" />
                )}
              </button>
            )}
          </div>
        </div>

        <p className="mt-1.5 px-1 text-center text-[10px] text-[#9b97b5]">
          TechPilot can make mistakes. Verify critical findings and generated code before shipping.
        </p>
      </div>
    </div>
  );
}
