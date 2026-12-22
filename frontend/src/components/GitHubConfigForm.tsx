import { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Github,
  Loader2,
  LockKeyhole,
  Save,
} from "lucide-react";
import { api, getErrorMessage } from "../lib/api";
import type { ToastKind } from "./Toast";

interface GitHubConfigFormProps {
  projectId: string;
  projectName: string;
  onSaved: () => void | Promise<void>;
  onNotify: (kind: ToastKind, message: string) => void;
  initial?: {
    repo_full_name?: string | null;
    branch?: string | null;
    root_path?: string | null;
    enabled?: boolean;
  };
}

export default function GitHubConfigForm({
  projectId,
  projectName,
  onSaved,
  onNotify,
  initial,
}: GitHubConfigFormProps) {
  const [repo, setRepo] = useState(initial?.repo_full_name ?? "");
  const [branch, setBranch] = useState(initial?.branch ?? "main");
  const [rootPath, setRootPath] = useState(initial?.root_path ?? "");
  const [token, setToken] = useState("");
  const [enabled, setEnabled] = useState(initial?.enabled ?? true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const repoValid = /^[^/\s]+\/[^/\s]+$/.test(repo.trim());

  const save = async () => {
    if (!repoValid || saving) return;
    setSaving(true);
    setError(null);
    try {
      await api.saveGitHubConfig(projectId, {
        repo_full_name: repo.trim(),
        branch: branch.trim() || "main",
        root_path: rootPath.trim(),
        token: token.trim() || null,
        enabled,
        validate: true,
      });
      setToken("");
      onNotify("success", "GitHub repository validated and connected. The access token is encrypted at rest.");
      await onSaved();
    } catch (saveError) {
      const message = getErrorMessage(saveError);
      setError(message);
      onNotify("error", message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] p-5">
      <div className="flex items-start gap-3">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-brand-200 bg-brand-50 text-brand-600">
          <Github className="h-4 w-4" />
        </div>
        <div>
          <h3 className="text-sm font-semibold text-[#28243D]">Connect GitHub</h3>
          <p className="mt-0.5 text-[11px] leading-5 text-[#77738D]">
            Configure the authorized repository for {projectName}. Only administrators can save
            credentials, and tokens are never returned to the browser.
          </p>
        </div>
      </div>

      <div className="mt-4 space-y-3">
        <div>
          <label htmlFor="github-repo" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
            Repository (owner/name)
          </label>
          <input
            id="github-repo"
            value={repo}
            onChange={(event) => setRepo(event.target.value)}
            placeholder="sakthidevi25-arch/payroll-service"
            className="field py-2 text-[11px]"
            autoComplete="off"
          />
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="github-branch" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
              Base branch
            </label>
            <input
              id="github-branch"
              value={branch}
              onChange={(event) => setBranch(event.target.value)}
              placeholder="main"
              className="field py-2 text-[11px]"
              autoComplete="off"
            />
          </div>
          <div>
            <label htmlFor="github-root" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
              Root path (optional)
            </label>
            <input
              id="github-root"
              value={rootPath}
              onChange={(event) => setRootPath(event.target.value)}
              placeholder="src"
              className="field py-2 text-[11px]"
              autoComplete="off"
            />
          </div>
        </div>

        <div>
          <label htmlFor="github-token" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
            Fine-grained access token
          </label>
          <input
            id="github-token"
            type="password"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            placeholder="github_pat_…"
            className="field py-2 text-[11px]"
            autoComplete="new-password"
          />
          <p className="mt-1 flex items-start gap-1 text-[9.5px] leading-4 text-[#9b97b5]">
            <LockKeyhole className="mt-0.5 h-3 w-3 shrink-0" />
            Needs Contents read/write and Pull requests read/write. Workflow files also require
            Workflows read/write. The token is encrypted before storage and is never returned by
            the API.
          </p>
        </div>

        <label className="flex cursor-pointer items-start gap-2 rounded-xl border border-[#E5E0F5] bg-[#F8F7FF] px-2.5 py-2 text-[10px] leading-4 text-[#4b4763]">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(event) => setEnabled(event.target.checked)}
            className="mt-0.5 h-3 w-3 accent-brand-500"
          />
          Enable GitHub browsing, document sync and approved code commits for this project
        </label>

        {error && (
          <div className="flex items-start gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-2.5 py-2 text-[10px] leading-4 text-rose-700">
            <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <button
          type="button"
          onClick={() => void save()}
          disabled={!repoValid || !token.trim() || saving}
          className="primary-button w-full px-3 py-2 text-[11px]"
        >
          {saving ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Save className="h-3.5 w-3.5" />
          )}
          {saving ? "Saving encrypted credentials…" : "Save GitHub connection"}
        </button>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E5E0F5] pt-3 text-[9.5px] text-[#9b97b5]">
          <a
            href="https://github.com/sakthidevi25-arch/"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 hover:text-brand-600"
          >
            <Github className="h-3 w-3" />
            github.com/sakthidevi25-arch
            <ExternalLink className="h-2.5 w-2.5" />
          </a>
          <span className="inline-flex items-center gap-1 text-teal-700">
            <CheckCircle2 className="h-3 w-3" />
            Audit logged
          </span>
        </div>
      </div>
    </section>
  );
}
