import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Database,
  FileText,
  Github,
  Loader2,
  MessageSquare,
  ShieldCheck,
  X,
} from "lucide-react";
import type { AttachmentDestination, ChatAttachmentOptions } from "../types";
import { ATTACHMENT_DESTINATIONS } from "../lib/constants";
import { formatBytes } from "../lib/format";
import { cn } from "../lib/utils";

const DESTINATION_ICONS = {
  temporary: MessageSquare,
  project: Database,
  github: Github,
};

interface ChatAttachmentPanelProps {
  file: File;
  options: ChatAttachmentOptions | null;
  uploading: boolean;
  error: string | null;
  onConfirm: (destination: AttachmentDestination) => void;
  onCancel: () => void;
  onConfigureGitHub?: () => void;
}

export default function ChatAttachmentPanel({
  file,
  options,
  uploading,
  error,
  onConfirm,
  onCancel,
  onConfigureGitHub,
}: ChatAttachmentPanelProps) {
  const [destination, setDestination] = useState<AttachmentDestination>("temporary");
  const [confirmed, setConfirmed] = useState(false);

  useEffect(() => {
    setDestination("temporary");
    setConfirmed(false);
  }, [file]);

  const permanent = destination === "project" || destination === "github";
  const githubUnavailable = destination === "github" && options !== null && !options.github_connected;
  const blocked = uploading || (permanent && (!confirmed || githubUnavailable));
  const extension = file.name.split(".").pop()?.toUpperCase() || "FILE";

  return (
    <div className="mb-2 rounded-2xl border border-brand-200 bg-[#FBFAFF] p-3">
      <div className="flex items-start gap-2.5">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-brand-200 bg-[#FBF9FF] text-brand-600">
          <FileText className="h-4 w-4" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-xs font-semibold text-[#28243D]" title={file.name}>
            {file.name}
          </p>
          <p className="mt-0.5 text-[10px] text-[#9b97b5]">
            {extension} · {formatBytes(file.size) || "0 B"} ·{" "}
            {options ? options.project_name : "Resolving project…"}
          </p>
        </div>
        <button
          type="button"
          onClick={onCancel}
          disabled={uploading}
          className="rounded-lg p-1 text-[#9b97b5] transition hover:bg-[#FBF9FF] hover:text-[#28243D] disabled:opacity-40"
          aria-label="Remove attachment"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="mt-3 space-y-1.5">
        {ATTACHMENT_DESTINATIONS.map((option) => {
          const Icon = DESTINATION_ICONS[option.id];
          const unconfigured =
            option.id === "github" && options !== null && !options.github_connected;
          return (
            <label
              key={option.id}
              className={cn(
                "flex cursor-pointer items-start gap-2 rounded-xl border p-2 transition",
                destination === option.id
                  ? "border-brand-300 bg-[#FBF9FF] shadow-sm"
                  : "border-transparent hover:border-[#E5E0F5] hover:bg-[#FBF9FF]/70",
                unconfigured && "border-amber-200 bg-amber-50/40",
              )}
            >
              <input
                type="radio"
                name="attachment-destination"
                value={option.id}
                checked={destination === option.id}
                disabled={uploading || unconfigured}
                onChange={() => {
                  setDestination(option.id);
                  setConfirmed(false);
                }}
                className="mt-0.5 h-3 w-3 accent-brand-500"
              />
              <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-500" />
              <span className="min-w-0 flex-1">
                <span className="block text-[11px] font-medium text-[#28243D]">
                  {option.label}
                </span>
                <span className="mt-0.5 block text-[10px] leading-4 text-[#77738D]">
                  {option.description}
                </span>
                {unconfigured && (
                  <span className="mt-1 block rounded-lg border border-amber-200 bg-amber-50 p-2 text-[10px] leading-4 text-amber-900">
                    <span className="flex items-start gap-1 font-medium">
                      <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                      GitHub is not configured for this project.
                    </span>
                    <span className="mt-1 block text-amber-800">
                       A project administrator must connect an authorized repository and encrypted
                       access token. Uploading is a separate confirmed commit; later code changes
                       are proposed and committed only after review on a feature branch.
                    </span>
                    <span className="mt-1.5 flex flex-wrap items-center gap-2">
                      {onConfigureGitHub && (
                        <button
                          type="button"
                          onClick={(event) => {
                            event.preventDefault();
                            onConfigureGitHub();
                          }}
                          className="rounded-md border border-amber-300 bg-[#FBF9FF] px-2 py-1 font-medium text-amber-900 hover:bg-amber-100"
                        >
                          Configure GitHub
                        </button>
                      )}
                      <a
                        href="https://github.com/sakthidevi25-arch/"
                        target="_blank"
                        rel="noreferrer"
                        onClick={(event) => event.stopPropagation()}
                        className="font-medium underline decoration-amber-400 underline-offset-2 hover:text-amber-950"
                      >
                        Open GitHub account
                      </a>
                    </span>
                  </span>
                )}
              </span>
            </label>
          );
        })}
      </div>

      {destination === "temporary" && options && (
        <p className="mt-2 flex items-center gap-1.5 text-[10px] text-[#77738D]">
          <ShieldCheck className="h-3 w-3 text-teal-500" />
          Temporary files expire after {options.temporary_retention_hours} hours and are never
          indexed permanently.
        </p>
      )}

      {permanent && (
        <label className="mt-2 flex cursor-pointer items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-2.5 py-2 text-[10px] leading-4 text-amber-900">
          <input
            type="checkbox"
            checked={confirmed}
            disabled={uploading || githubUnavailable}
            onChange={(event) => setConfirmed(event.target.checked)}
            className="mt-0.5 h-3 w-3 accent-amber-600"
          />
          <span>
            I understand this permanently stores the original file in the selected project
            {destination === "github" ? " and uploads it to the configured GitHub repository" : ""}.
          </span>
        </label>
      )}

      {error && (
        <div className="mt-2 flex items-start gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-2.5 py-2 text-[10px] leading-4 text-rose-700">
          <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="mt-2.5 flex items-center justify-end gap-2">
        <button
          type="button"
          onClick={onCancel}
          disabled={uploading}
          className="ghost-button px-3 py-1.5 text-[11px]"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={() => onConfirm(destination)}
          disabled={blocked}
          className="primary-button px-3 py-1.5 text-[11px]"
        >
          {uploading && <Loader2 className="h-3 w-3 animate-spin" />}
          {uploading
            ? "Processing…"
            : destination === "temporary"
              ? "Attach to conversation"
              : destination === "github"
                ? "Confirm GitHub upload"
                : "Confirm permanent upload"}
        </button>
      </div>
    </div>
  );
}
