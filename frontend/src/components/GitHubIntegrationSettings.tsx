import { useEffect, useState } from "react";
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  FolderOpen,
  GitBranch,
  Github,
  KeyRound,
  Loader2,
  LockKeyhole,
  PlugZap,
  Save,
  ShieldAlert,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import type {
  GitHubConfigInfo,
  GitHubConnectionStatus,
  GitHubValidationResponse,
  ProjectInfo,
} from "../types";
import { api, getErrorMessage } from "../lib/api";
import { formatDateTime } from "../lib/format";
import { cn } from "../lib/utils";
import type { ToastKind } from "./Toast";

interface GitHubIntegrationSettingsProps {
  initialProjectId?: string | null;
  onNotify: (kind: ToastKind, message: string) => void;
}

const STATUS_LABELS: Record<GitHubConnectionStatus, string> = {
  unverified: "Configured, not validated",
  validated: "Connected and validated",
  failed: "Connection needs attention",
};

function splitRepo(value?: string | null): { owner: string; name: string } {
  if (!value) return { owner: "", name: "" };
  const [owner, name] = value.split("/", 2);
  return { owner: owner ?? "", name: name ?? "" };
}

export default function GitHubIntegrationSettings({
  initialProjectId,
  onNotify,
}: GitHubIntegrationSettingsProps) {
  const [projects, setProjects] = useState<ProjectInfo[]>([]);
  const [projectId, setProjectId] = useState(initialProjectId ?? "");
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [config, setConfig] = useState<GitHubConfigInfo | null>(null);
  const [configLoading, setConfigLoading] = useState(false);

  const [account, setAccount] = useState("");
  const [repository, setRepository] = useState("");
  const [branch, setBranch] = useState("main");
  const [rootPath, setRootPath] = useState("");
  const [token, setToken] = useState("");
  const [enabled, setEnabled] = useState(true);

  const [validation, setValidation] = useState<GitHubValidationResponse | null>(null);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const busy = saving || testing || disconnecting;

  useEffect(() => {
    let cancelled = false;
    setProjectsLoading(true);
    api
      .projects()
      .then((response) => {
        if (cancelled) return;
        setProjects(response.items);
        const preferred = initialProjectId
          ? response.items.find((project) => project.id === initialProjectId)
          : undefined;
        setProjectId((current) => {
          if (current && response.items.some((project) => project.id === current)) {
            return current;
          }
          return preferred?.id ?? response.items[0]?.id ?? "";
        });
      })
      .catch((loadError) => {
        if (!cancelled) setError(getErrorMessage(loadError));
      })
      .finally(() => {
        if (!cancelled) setProjectsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [initialProjectId]);

  useEffect(() => {
    if (!projectId) {
      setConfig(null);
      return;
    }
    let cancelled = false;
    setConfigLoading(true);
    setError(null);
    setValidation(null);
    setConfirmDisconnect(false);
    api
      .githubConfig(projectId)
      .then((response) => {
        if (cancelled) return;
        setConfig(response);
        const repo = splitRepo(response.repo_full_name);
        setAccount(response.account ?? repo.owner);
        setRepository(repo.name);
        setBranch(response.branch ?? "main");
        setRootPath(response.root_path ?? "");
        setEnabled(response.connected ? response.enabled : true);
        setToken("");
      })
      .catch((loadError) => {
        if (!cancelled) {
          setConfig(null);
          setError(getErrorMessage(loadError));
        }
      })
      .finally(() => {
        if (!cancelled) setConfigLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  const repoFullName = `${account.trim().replace(/^@/, "")}/${repository.trim()}`;
  const repoValid =
    account.trim().length > 0 &&
    repository.trim().length > 0 &&
    !repository.includes("/") &&
    !/\s/.test(repoFullName);
  const hasStoredToken = Boolean(config?.token_configured);
  const canSubmit = repoValid && Boolean(token.trim() || hasStoredToken);
  const status: GitHubConnectionStatus = config?.token_configured
    ? config.validation_status
    : "unverified";

  const refreshConfig = async () => {
    if (!projectId) return;
    const latest = await api.githubConfig(projectId);
    setConfig(latest);
  };

  const testConnection = async () => {
    if (!projectId || !canSubmit || busy) {
      setError("Enter the account, repository and access token before testing.");
      return;
    }
    setTesting(true);
    setError(null);
    setValidation(null);
    try {
      const result = await api.validateGitHubConfig(projectId, {
        repo_full_name: repoFullName,
        branch: branch.trim() || "main",
        root_path: rootPath.trim(),
        token: token.trim() || null,
      });
      setValidation(result);
      if (result.valid) {
        onNotify("success", result.message);
        if (hasStoredToken && !token.trim()) await refreshConfig();
      } else {
        onNotify("error", result.message);
      }
    } catch (testError) {
      const message = getErrorMessage(testError);
      setError(message);
      onNotify("error", message);
    } finally {
      setTesting(false);
    }
  };

  const saveConnection = async () => {
    if (!projectId || !canSubmit || busy) {
      setError("Enter the account, repository and access token before connecting.");
      return;
    }
    setSaving(true);
    setError(null);
    setValidation(null);
    try {
      const saved = await api.saveGitHubConfig(projectId, {
        repo_full_name: repoFullName,
        branch: branch.trim() || "main",
        root_path: rootPath.trim(),
        token: token.trim() || null,
        enabled,
        validate: true,
      });
      setConfig(saved);
      setAccount(saved.account ?? account);
      setToken("");
      onNotify(
        "success",
        hasStoredToken
          ? "GitHub configuration updated and validated."
          : "GitHub connected and validated. The access token is encrypted at rest.",
      );
    } catch (saveError) {
      const message = getErrorMessage(saveError);
      setError(message);
      onNotify("error", message);
    } finally {
      setSaving(false);
    }
  };

  const disconnect = async () => {
    if (!projectId || disconnecting) return;
    if (!confirmDisconnect) {
      setConfirmDisconnect(true);
      return;
    }
    setDisconnecting(true);
    setError(null);
    try {
      await api.removeGitHubConfig(projectId);
      setConfig(null);
      setValidation(null);
      setAccount("");
      setRepository("");
      setBranch("main");
      setRootPath("");
      setToken("");
      setEnabled(true);
      setConfirmDisconnect(false);
      onNotify("success", "GitHub was disconnected from this project.");
    } catch (removeError) {
      const message = getErrorMessage(removeError);
      setError(message);
      onNotify("error", message);
    } finally {
      setDisconnecting(false);
    }
  };

  return (
    <div className="space-y-4">
      <section className="rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] p-4">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-brand-200 bg-brand-50 text-brand-600">
            <Github className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-semibold text-[#28243D]">GitHub integration</h3>
            <p className="mt-0.5 text-[11px] leading-5 text-[#77738D]">
              Connect a repository for code browsing, document sync and approved Code Assistant
              commits. Only administrators can read or change these credentials.
            </p>
          </div>
          <span
            className={cn(
              "shrink-0 rounded-full px-2 py-1 text-[9px] font-semibold uppercase tracking-wide",
              status === "validated"
                ? "bg-teal-50 text-teal-700"
                : status === "failed"
                  ? "bg-rose-50 text-rose-600"
                  : config?.token_configured
                    ? "bg-amber-50 text-amber-700"
                    : "bg-slate-100 text-slate-500",
            )}
          >
            {config?.token_configured ? STATUS_LABELS[status] : "Not connected"}
          </span>
        </div>

        <div className="mt-4">
          <label htmlFor="github-settings-project" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
            Project
          </label>
          <select
            id="github-settings-project"
            value={projectId}
            onChange={(event) => setProjectId(event.target.value)}
            className="field py-2 text-[11px]"
            disabled={projectsLoading || projects.length === 0}
          >
            {projects.length === 0 && <option value="">No projects available</option>}
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        </div>
      </section>

      {configLoading ? (
        <div className="flex items-center justify-center gap-2 rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] px-4 py-10 text-[11px] text-[#77738D]">
          <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
          Loading GitHub configuration...
        </div>
      ) : (
        <>
          {config?.token_configured && (
            <section className="rounded-2xl border border-[#E5E0F5] bg-[#FBFAFF] p-4">
              <div className="flex items-center gap-2">
                {status === "validated" ? (
                  <ShieldCheck className="h-4 w-4 text-teal-600" />
                ) : status === "failed" ? (
                  <ShieldAlert className="h-4 w-4 text-rose-600" />
                ) : (
                  <AlertCircle className="h-4 w-4 text-amber-600" />
                )}
                <p className="text-xs font-semibold text-[#28243D]">{STATUS_LABELS[status]}</p>
              </div>
              <dl className="mt-3 grid gap-x-4 gap-y-2 text-[10.5px] sm:grid-cols-2">
                <div>
                  <dt className="text-[#9b97b5]">Repository</dt>
                  <dd className="mt-0.5 truncate font-medium text-[#28243D]">
                    {config.repo_full_name || "Not set"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[#9b97b5]">Account / organization</dt>
                  <dd className="mt-0.5 truncate font-medium text-[#28243D]">
                    {config.account || "Not set"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[#9b97b5]">Base branch</dt>
                  <dd className="mt-0.5 font-medium text-[#28243D]">{config.branch || "main"}</dd>
                </div>
                <div>
                  <dt className="text-[#9b97b5]">Storage folder</dt>
                  <dd className="mt-0.5 truncate font-medium text-[#28243D]">
                    {config.root_path || "Repository root"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[#9b97b5]">Last validated</dt>
                  <dd className="mt-0.5 font-medium text-[#28243D]">
                    {config.last_validated_at ? formatDateTime(config.last_validated_at) : "Never"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[#9b97b5]">Access token</dt>
                  <dd className="mt-0.5 inline-flex items-center gap-1 font-medium text-teal-700">
                    <LockKeyhole className="h-3 w-3" />
                    Encrypted and hidden
                  </dd>
                </div>
              </dl>
              {config.last_validation_error && (
                <p className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-2 text-[10px] leading-4 text-rose-700">
                  {config.last_validation_error}
                </p>
              )}
            </section>
          )}

          <section className="rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] p-4">
            <h4 className="text-xs font-semibold text-[#28243D]">
              {config?.token_configured ? "Update connection" : "Connect repository"}
            </h4>
            <div className="mt-3 space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="github-settings-account" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
                    Account or organization
                  </label>
                  <div className="relative">
                    <Building2 className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#9b97b5]" />
                    <input
                      id="github-settings-account"
                      value={account}
                      onChange={(event) => setAccount(event.target.value)}
                      placeholder="sakthidevi25-arch"
                      className="field py-2 pl-8 text-[11px]"
                      autoComplete="off"
                    />
                  </div>
                </div>
                <div>
                  <label htmlFor="github-settings-repository" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
                    Repository name
                  </label>
                  <div className="relative">
                    <Github className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#9b97b5]" />
                    <input
                      id="github-settings-repository"
                      value={repository}
                      onChange={(event) => setRepository(event.target.value)}
                      placeholder="payroll-service"
                      className="field py-2 pl-8 text-[11px]"
                      autoComplete="off"
                    />
                  </div>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="github-settings-branch" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
                    Base branch
                  </label>
                  <div className="relative">
                    <GitBranch className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#9b97b5]" />
                    <input
                      id="github-settings-branch"
                      value={branch}
                      onChange={(event) => setBranch(event.target.value)}
                      placeholder="main"
                      className="field py-2 pl-8 text-[11px]"
                      autoComplete="off"
                    />
                  </div>
                </div>
                <div>
                  <label htmlFor="github-settings-root" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
                    Storage folder (optional)
                  </label>
                  <div className="relative">
                    <FolderOpen className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#9b97b5]" />
                    <input
                      id="github-settings-root"
                      value={rootPath}
                      onChange={(event) => setRootPath(event.target.value)}
                      placeholder="docs"
                      className="field py-2 pl-8 text-[11px]"
                      autoComplete="off"
                    />
                  </div>
                </div>
              </div>

              <div>
                <label htmlFor="github-settings-token" className="mb-1 block text-[10px] font-semibold text-[#4b4763]">
                  Fine-grained access token
                </label>
                <div className="relative">
                  <KeyRound className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#9b97b5]" />
                  <input
                    id="github-settings-token"
                    type="password"
                    value={token}
                    onChange={(event) => setToken(event.target.value)}
                    placeholder={
                      hasStoredToken
                        ? "Leave blank to keep the existing token"
                        : "github_pat_..."
                    }
                    className="field py-2 pl-8 text-[11px]"
                    autoComplete="new-password"
                  />
                </div>
                <p className="mt-1 flex items-start gap-1 text-[9.5px] leading-4 text-[#9b97b5]">
                  <LockKeyhole className="mt-0.5 h-3 w-3 shrink-0" />
                  Requires Contents read/write and Pull requests read/write. Workflow files also
                  require Workflows read/write. Tokens are encrypted before storage and are never
                  returned to the browser.
                </p>
              </div>

              <label className="flex cursor-pointer items-start gap-2 rounded-xl border border-[#E5E0F5] bg-[#F8F7FF] px-2.5 py-2 text-[10px] leading-4 text-[#4b4763]">
                <input
                  type="checkbox"
                  checked={enabled}
                  onChange={(event) => setEnabled(event.target.checked)}
                  className="mt-0.5 h-3 w-3 accent-brand-500"
                />
                Enable GitHub browsing, document sync and approved Code Assistant commits for this
                project
              </label>

              {error && (
                <div className="flex items-start gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-2.5 py-2 text-[10px] leading-4 text-rose-700">
                  <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              {validation && (
                <div
                  className={cn(
                    "rounded-xl border px-2.5 py-2",
                    validation.valid
                      ? "border-teal-200 bg-teal-50"
                      : "border-rose-200 bg-rose-50",
                  )}
                >
                  <p
                    className={cn(
                      "flex items-start gap-1.5 text-[10px] font-medium leading-4",
                      validation.valid ? "text-teal-800" : "text-rose-700",
                    )}
                  >
                    {validation.valid ? (
                      <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0" />
                    ) : (
                      <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
                    )}
                    {validation.message}
                  </p>
                  <ul className="mt-1.5 space-y-1">
                    {validation.checks.map((check) => (
                      <li
                        key={check.name}
                        className="flex items-start gap-1.5 text-[9.5px] leading-4 text-[#4b4763]"
                      >
                        <span
                          className={cn(
                            "mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full",
                            check.status === "passed"
                              ? "bg-teal-500"
                              : check.status === "warning"
                                ? "bg-amber-500"
                                : check.status === "skipped"
                                  ? "bg-slate-400"
                                  : "bg-rose-500",
                          )}
                        />
                        <span>
                          <strong className="font-semibold text-[#28243D]">{check.name}:</strong>{" "}
                          {check.detail}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => void saveConnection()}
                  disabled={!canSubmit || busy}
                  className="primary-button px-3 py-2 text-[11px]"
                >
                  {saving ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Save className="h-3.5 w-3.5" />
                  )}
                  {saving
                    ? "Validating and saving..."
                    : config?.token_configured
                      ? "Update configuration"
                      : "Connect GitHub"}
                </button>
                <button
                  type="button"
                  onClick={() => void testConnection()}
                  disabled={!canSubmit || busy}
                  className="ghost-button px-3 py-2 text-[11px]"
                >
                  {testing ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <PlugZap className="h-3.5 w-3.5" />
                  )}
                  {testing ? "Testing..." : "Test connection"}
                </button>
                {config?.token_configured && (
                  <button
                    type="button"
                    onClick={() => void disconnect()}
                    disabled={busy}
                    className={cn(
                      "ml-auto inline-flex items-center gap-1.5 rounded-lg px-2.5 py-2 text-[11px] font-medium transition disabled:opacity-50",
                      confirmDisconnect
                        ? "bg-rose-500 text-white hover:bg-rose-400"
                        : "text-rose-600 hover:bg-rose-50",
                    )}
                  >
                    {disconnecting ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Trash2 className="h-3.5 w-3.5" />
                    )}
                    {confirmDisconnect ? "Confirm disconnect" : "Disconnect"}
                  </button>
                )}
              </div>
              {confirmDisconnect && (
                <button
                  type="button"
                  onClick={() => setConfirmDisconnect(false)}
                  className="text-[10px] text-[#77738D] underline-offset-2 hover:underline"
                  disabled={disconnecting}
                >
                  Cancel disconnect
                </button>
              )}
            </div>
          </section>

          {projects.length === 0 && !projectsLoading && (
            <p className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[10px] text-amber-800">
              Create a project before configuring GitHub.
            </p>
          )}
        </>
      )}
    </div>
  );
}
