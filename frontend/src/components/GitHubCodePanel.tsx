import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  FileCode2,
  Folder,
  GitBranch,
  GitCommit,
  Github,
  Loader2,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  X,
  XCircle,
} from "lucide-react";
import type {
  GitHubBranchInfo,
  GitHubCodeConnection,
  GitHubCodeEntry,
  GitHubCodeFile,
  GitHubCodeProposal,
  GitHubRepositoryInfo,
  GitHubValidationCheck,
} from "../types";
import { api, getErrorMessage } from "../lib/api";
import { formatBytes } from "../lib/format";
import { cn } from "../lib/utils";
import type { ToastKind } from "./Toast";
import GitHubConfigForm from "./GitHubConfigForm";

type ReviewTab = "diff" | "original" | "proposed";

interface GitHubCodePanelProps {
  open: boolean;
  onClose: () => void;
  projectId: string | null;
  projectName?: string | null;
  initialProposalId?: string | null;
  onNotify: (kind: ToastKind, message: string) => void;
  onGitHubConfigured: () => void;
}

function validationIcon(status: GitHubValidationCheck["status"]) {
  if (status === "passed") return <CheckCircle2 className="h-3.5 w-3.5 text-teal-600" />;
  if (status === "failed") return <XCircle className="h-3.5 w-3.5 text-rose-600" />;
  if (status === "warning") return <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />;
  return <ShieldCheck className="h-3.5 w-3.5 text-[#9b97b5]" />;
}

function validationClasses(status: GitHubValidationCheck["status"]) {
  if (status === "passed") return "border-teal-200 bg-teal-50/60";
  if (status === "failed") return "border-rose-200 bg-rose-50";
  if (status === "warning") return "border-amber-200 bg-amber-50";
  return "border-[#E5E0F5] bg-[#F8F7FF]";
}

function CodeView({
  value,
  variant,
}: {
  value: string;
  variant: ReviewTab;
}) {
  const lines = useMemo(() => value.replace(/\r\n/g, "\n").split("\n"), [value]);

  if (variant === "diff") {
    return (
      <div className="max-h-[420px] overflow-auto rounded-xl border border-[#E5E0F5] bg-[#FBFAFF]">
        <pre className="min-w-max py-2 text-[11.5px] leading-5">
          {lines.map((line, index) => {
            const added = line.startsWith("+") && !line.startsWith("+++");
            const removed = line.startsWith("-") && !line.startsWith("---");
            return (
              <span
                key={`${index}-${line.slice(0, 12)}`}
                className={cn(
                  "block whitespace-pre px-3 font-mono",
                  added && "bg-emerald-50 text-emerald-800",
                  removed && "bg-rose-50 text-rose-800",
                  line.startsWith("@@") && "bg-brand-50 font-semibold text-brand-700",
                )}
              >
                {line || " "}
              </span>
            );
          })}
        </pre>
      </div>
    );
  }

  return (
    <div className="max-h-[420px] overflow-auto rounded-xl border border-[#E5E0F5] bg-[#FBFAFF]">
      <pre className="min-w-max py-2 text-[11.5px] leading-5">
        {lines.map((line, index) => (
          <span key={index} className="flex whitespace-pre font-mono">
            <span className="sticky left-0 w-11 shrink-0 select-none border-r border-[#E5E0F5] bg-[#F6F4FC] px-2 text-right text-[#b0abc5]">
              {index + 1}
            </span>
            <span className="px-3 text-[#3d3852]">{line || " "}</span>
          </span>
        ))}
      </pre>
    </div>
  );
}

export default function GitHubCodePanel({
  open,
  onClose,
  projectId,
  projectName,
  initialProposalId,
  onNotify,
  onGitHubConfigured,
}: GitHubCodePanelProps) {
  const [connection, setConnection] = useState<GitHubCodeConnection | null>(null);
  const [connectionLoading, setConnectionLoading] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [isAdmin, setIsAdmin] = useState<boolean | null>(null);

  const [repositories, setRepositories] = useState<GitHubRepositoryInfo[]>([]);
  const [repo, setRepo] = useState("");
  const [branches, setBranches] = useState<GitHubBranchInfo[]>([]);
  const [branch, setBranch] = useState("");
  const [defaultBranch, setDefaultBranch] = useState<string | null>(null);

  const [folder, setFolder] = useState("");
  const [entries, setEntries] = useState<GitHubCodeEntry[]>([]);
  const [search, setSearch] = useState("");
  const [searching, setSearching] = useState(false);
  const [browserLoading, setBrowserLoading] = useState(false);
  const [browserError, setBrowserError] = useState<string | null>(null);

  const [selectedFile, setSelectedFile] = useState<GitHubCodeFile | null>(null);
  const [fileLoading, setFileLoading] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  const [instruction, setInstruction] = useState("");
  const [proposal, setProposal] = useState<GitHubCodeProposal | null>(null);
  const [generating, setGenerating] = useState(false);
  const [proposalError, setProposalError] = useState<string | null>(null);
  const [reviewTab, setReviewTab] = useState<ReviewTab>("diff");
  const [showReject, setShowReject] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const [validating, setValidating] = useState(false);
  const [approvalChecked, setApprovalChecked] = useState(false);
  const [createPr, setCreatePr] = useState(true);
  const [commitMessage, setCommitMessage] = useState("");
  const [committing, setCommitting] = useState(false);

  const [recent, setRecent] = useState<GitHubCodeProposal[]>([]);
  const [recentLoading, setRecentLoading] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);

  const resetBrowser = useCallback(() => {
    setFolder("");
    setEntries([]);
    setSearch("");
    setSelectedFile(null);
    setFileError(null);
    setProposal(null);
    setProposalError(null);
    setShowReject(false);
    setRejectReason("");
    setApprovalChecked(false);
  }, []);

  const loadRecent = useCallback(async () => {
    if (!projectId) return;
    setRecentLoading(true);
    try {
      const response = await api.githubCodeProposals(projectId, 8);
      setRecent(response.items);
    } catch {
      setRecent([]);
    } finally {
      setRecentLoading(false);
    }
  }, [projectId]);

  const loadFiles = useCallback(
    async (repoName: string, branchName: string, path: string, query = "") => {
      if (!projectId || !repoName || !branchName) return;
      setBrowserLoading(true);
      setBrowserError(null);
      try {
        const response = await api.githubCodeFiles(projectId, {
          repo: repoName,
          branch: branchName,
          path,
          search: query || null,
        });
        setEntries(response.items);
        setFolder(path);
        setSearch(query);
      } catch (loadError) {
        setBrowserError(getErrorMessage(loadError));
        setEntries([]);
      } finally {
        setBrowserLoading(false);
      }
    },
    [projectId],
  );

  const loadBranches = useCallback(
    async (repoName: string, preferredBranch?: string | null) => {
      if (!projectId || !repoName) return "";
      const response = await api.githubCodeBranches(projectId, repoName);
      setBranches(response.items);
      setDefaultBranch(response.default_branch ?? null);
      const nextBranch =
        (preferredBranch &&
          response.items.some((item) => item.name === preferredBranch) &&
          preferredBranch) ||
        response.default_branch ||
        response.items[0]?.name ||
        preferredBranch ||
        "main";
      setBranch(nextBranch);
      await loadFiles(repoName, nextBranch, "");
      return nextBranch;
    },
    [loadFiles, projectId],
  );

  const loadWorkspace = useCallback(async () => {
    if (!projectId) return;
    setConnectionLoading(true);
    setConnectionError(null);
    setRepositories([]);
    setBranches([]);
    resetBrowser();
    try {
      const [me, codeConnection] = await Promise.all([
        api.me().catch(() => null),
        api.githubCodeConnection(projectId),
      ]);
      setIsAdmin(me?.role === "admin");
      setConnection(codeConnection);
      if (!codeConnection.connected) return;

      const repoResponse = await api.githubCodeRepositories(projectId);
      setRepositories(repoResponse.items);
      const nextRepo =
        codeConnection.repo_full_name ||
        repoResponse.configured_repo ||
        repoResponse.items[0]?.full_name ||
        "";
      setRepo(nextRepo);
      if (nextRepo) {
        await loadBranches(nextRepo, codeConnection.branch);
      }
      await loadRecent();
      if (initialProposalId) {
        const selected = await api.githubCodeProposal(projectId, initialProposalId);
        setSelectedFile(null);
        setProposal(selected);
        setCommitMessage(`Update ${selected.file_path} via TechPilot AI`);
      }
    } catch (loadError) {
      setConnectionError(getErrorMessage(loadError));
    } finally {
      setConnectionLoading(false);
    }
  }, [initialProposalId, loadBranches, loadRecent, projectId, resetBrowser]);

  useEffect(() => {
    if (!open) return;
    void loadWorkspace();
  }, [open, loadWorkspace]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [open, onClose]);

  useEffect(() => {
    if (!proposal) return;
    setReviewTab("diff");
    setShowReject(false);
    setRejectReason("");
    setApprovalChecked(false);
  }, [proposal?.id]);

  const handleRepoChange = async (repoName: string) => {
    setRepo(repoName);
    resetBrowser();
    try {
      await loadBranches(repoName);
    } catch (loadError) {
      setBrowserError(getErrorMessage(loadError));
    }
  };

  const handleBranchChange = async (branchName: string) => {
    setBranch(branchName);
    resetBrowser();
    await loadFiles(repo, branchName, "");
  };

  const openEntry = async (entry: GitHubCodeEntry) => {
    if (!projectId) return;
    if (entry.type === "dir") {
      await loadFiles(repo, branch, entry.path);
      return;
    }
    setFileLoading(true);
    setFileError(null);
    setProposalError(null);
    try {
      const response = await api.githubCodeFile(projectId, {
        repo,
        branch,
        path: entry.path,
      });
      setSelectedFile(response);
      setProposal(null);
      setInstruction("");
      setShowReject(false);
    } catch (loadError) {
      setFileError(getErrorMessage(loadError));
      setSelectedFile(null);
    } finally {
      setFileLoading(false);
    }
  };

  const runSearch = async () => {
    if (!repo || !branch) return;
    setSearching(true);
    try {
      await loadFiles(repo, branch, folder, search.trim());
    } finally {
      setSearching(false);
    }
  };

  const clearSearch = async () => {
    setSearch("");
    await loadFiles(repo, branch, folder, "");
    searchRef.current?.focus();
  };

  const goBack = async () => {
    if (!folder) return;
    const parent = folder.includes("/") ? folder.slice(0, folder.lastIndexOf("/")) : "";
    await loadFiles(repo, branch, parent);
  };

  const generateProposal = async () => {
    if (!projectId || !selectedFile || !instruction.trim() || generating) return;
    setGenerating(true);
    setProposalError(null);
    try {
      const result = await api.createGitHubCodeProposal(projectId, {
        repo_full_name: selectedFile.repo_full_name,
        branch: selectedFile.branch,
        path: selectedFile.path,
        instruction: instruction.trim(),
        parent_id:
          proposal && proposal.status === "proposed" && proposal.file_path === selectedFile.path
            ? proposal.id
            : null,
      });
      setProposal(result);
      setCommitMessage(`Update ${selectedFile.name} via TechPilot AI`);
      onNotify("success", "AI proposal ready for review. Nothing has been committed.");
      await loadRecent();
    } catch (generateError) {
      const message = getErrorMessage(generateError);
      setProposalError(message);
      onNotify("error", message);
    } finally {
      setGenerating(false);
    }
  };

  const validateProposal = async () => {
    if (!projectId || !proposal || validating) return;
    setValidating(true);
    try {
      const updated = await api.validateGitHubCodeProposal(projectId, proposal.id);
      setProposal(updated);
      onNotify(
        updated.validation_results.some((item) => item.status === "failed")
          ? "info"
          : "success",
        updated.validation_results.some((item) => item.status === "failed")
          ? "Validation completed with failures. Review the checks below."
          : "Validation completed. Review skipped checks before committing.",
      );
      await loadRecent();
    } catch (validationError) {
      const message = getErrorMessage(validationError);
      setProposalError(message);
      onNotify("error", message);
    } finally {
      setValidating(false);
    }
  };

  const rejectProposal = async () => {
    if (!projectId || !proposal || reviewing) return;
    setReviewing(true);
    try {
      const updated = await api.rejectGitHubCodeProposal(
        projectId,
        proposal.id,
        rejectReason.trim() || null,
      );
      setProposal(updated);
      setShowReject(false);
      onNotify("info", "Proposal rejected. Nothing was committed.");
      await loadRecent();
    } catch (rejectError) {
      const message = getErrorMessage(rejectError);
      setProposalError(message);
      onNotify("error", message);
    } finally {
      setReviewing(false);
    }
  };

  const commitProposal = async () => {
    if (!projectId || !proposal || committing || !approvalChecked) return;
    setCommitting(true);
    setProposalError(null);
    try {
      const updated = await api.commitGitHubCodeProposal(projectId, proposal.id, {
        commit_message: commitMessage.trim() || null,
        create_pull_request: createPr,
      });
      setProposal(updated);
      onNotify(
        "success",
        updated.pr_error
          ? `Committed to ${updated.feature_branch}, but the pull request failed.`
          : updated.pr_url
            ? `Committed to ${updated.feature_branch} and opened a pull request.`
            : `Committed to ${updated.feature_branch}.`,
      );
      await loadRecent();
    } catch (commitError) {
      const message = getErrorMessage(commitError);
      setProposalError(message);
      onNotify("error", message);
      if (proposal) {
        try {
          const latest = await api.githubCodeProposal(projectId, proposal.id);
          setProposal(latest);
        } catch {
          // Keep the existing proposal if refresh fails.
        }
      }
      await loadRecent();
    } finally {
      setCommitting(false);
    }
  };

  if (!open) return null;

  const currentFolderLabel = folder ? folder.split("/").pop() : repo ? "/" : "";
  const reviewPath = proposal?.file_path ?? selectedFile?.path ?? "";
  const reviewRepo = proposal?.repo_full_name ?? selectedFile?.repo_full_name ?? "";
  const reviewRef = proposal?.base_branch ?? selectedFile?.branch ?? branch;
  const codeTargetUrl = reviewPath
    ? `https://github.com/${reviewRepo}/blob/${reviewRef}/${reviewPath}`
    : null;
  const hasFailingValidation = proposal?.validation_results.some(
    (item) => item.status === "failed",
  );
  const pending = proposal?.status === "proposed" || proposal?.status === "conflict";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4">
      <button
        type="button"
        aria-label="Close GitHub code workspace"
        className="absolute inset-0 bg-[#28243D]/35 backdrop-blur-sm"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="GitHub code workspace"
        className="relative z-10 flex h-[94vh] w-full max-w-[1440px] flex-col overflow-hidden rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] shadow-[0_40px_90px_-40px_rgba(40,36,61,0.4)]"
      >
        <header className="flex h-16 shrink-0 items-center gap-3 border-b border-[#E5E0F5] px-4 sm:px-5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#E5E0F5] bg-[#F0EDFF] text-brand-600">
            <Github className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-sm font-semibold text-[#28243D]">
              GitHub Code Workspace
            </h2>
            <p className="truncate text-[11px] text-[#77738D]">
              {connection?.connected
                ? `${repo || connection.repo_full_name} · ${branch || connection.branch} · ${projectName ?? "Project"}`
                : `Review and modify source files for ${projectName ?? "this project"}`}
            </p>
          </div>
          <span
            className={cn(
              "hidden items-center gap-1 rounded-full border px-2.5 py-1 text-[10px] font-medium sm:inline-flex",
              connection?.validated
                ? "border-teal-200 bg-teal-50 text-teal-700"
                : "border-amber-200 bg-amber-50 text-amber-700",
            )}
          >
            <Github className="h-3 w-3" />
            {connection?.connected
              ? connection.validated
                ? "Validated"
                : "Unverified"
              : "Not configured"}
          </span>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </header>

        {!projectId ? (
          <div className="flex flex-1 items-center justify-center p-6">
            <div className="max-w-md rounded-2xl border border-amber-200 bg-amber-50 p-5 text-center">
              <AlertTriangle className="mx-auto h-7 w-7 text-amber-500" />
              <p className="mt-2 text-sm font-semibold text-amber-900">No project selected</p>
              <p className="mt-1 text-xs leading-5 text-amber-800">
                Select a workspace backed by a project before using GitHub code editing.
              </p>
            </div>
          </div>
        ) : connectionLoading ? (
          <div className="flex flex-1 items-center justify-center gap-2 text-xs text-[#77738D]">
            <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
            Loading GitHub connection…
          </div>
        ) : connectionError ? (
          <div className="flex flex-1 items-center justify-center p-6">
            <div className="max-w-md rounded-2xl border border-rose-200 bg-rose-50 p-5 text-center">
              <AlertCircle className="mx-auto h-7 w-7 text-rose-500" />
              <p className="mt-2 text-sm font-semibold text-rose-800">
                GitHub could not be loaded
              </p>
              <p className="mt-1 text-xs leading-5 text-rose-700">{connectionError}</p>
              <button
                type="button"
                onClick={() => void loadWorkspace()}
                className="ghost-button mt-3 px-3 py-1.5 text-xs"
              >
                <RefreshCw className="h-3 w-3" />
                Try again
              </button>
            </div>
          </div>
        ) : !connection?.connected ? (
          <div className="flex-1 overflow-y-auto bg-[#FBFAFF] p-4 sm:p-6">
            <div className="mx-auto grid max-w-4xl gap-4 lg:grid-cols-[1fr_1.05fr]">
              <section className="rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] p-5">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-amber-200 bg-amber-50 text-amber-600">
                  <Github className="h-5 w-5" />
                </div>
                <h3 className="mt-3 text-sm font-semibold text-[#28243D]">
                  GitHub is not configured for this project
                </h3>
                <p className="mt-1.5 text-xs leading-5 text-[#77738D]">
                  TechPilot needs an administrator to connect an authorized GitHub repository
                  before it can browse, modify or commit source files.
                </p>
                <ol className="mt-4 space-y-3 text-xs leading-5 text-[#4b4763]">
                  <li className="flex gap-2">
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand-100 text-[10px] font-semibold text-brand-700">
                      1
                    </span>
                    <span>
                      Open your GitHub account and create a fine-grained personal access token
                      with <strong>Contents: Read and write</strong> and{" "}
                      <strong>Pull requests: Read and write</strong> for the repository.
                    </span>
                  </li>
                  <li className="flex gap-2">
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand-100 text-[10px] font-semibold text-brand-700">
                      2
                    </span>
                    <span>
                      Enter the repository as <code className="rounded bg-[#F0EDFF] px-1">owner/name</code>{" "}
                      and choose the base branch. TechPilot never commits directly to that branch.
                    </span>
                  </li>
                  <li className="flex gap-2">
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand-100 text-[10px] font-semibold text-brand-700">
                      3
                    </span>
                    <span>
                      Save the encrypted token. Every code change requires an explicit review and
                      approval before TechPilot creates a feature branch.
                    </span>
                  </li>
                </ol>
                <div className="mt-4 flex flex-wrap gap-2">
                  <a
                    href="https://github.com/sakthidevi25-arch/"
                    target="_blank"
                    rel="noreferrer"
                    className="ghost-button px-3 py-1.5 text-[11px]"
                  >
                    <Github className="h-3 w-3" />
                    Open GitHub account
                    <ExternalLink className="h-3 w-3" />
                  </a>
                  <a
                    href="https://github.com/settings/tokens?type=beta"
                    target="_blank"
                    rel="noreferrer"
                    className="ghost-button px-3 py-1.5 text-[11px]"
                  >
                    Create access token
                    <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
              </section>

              {isAdmin ? (
                <GitHubConfigForm
                  projectId={projectId}
                  projectName={projectName ?? "this project"}
                  onSaved={async () => {
                    onGitHubConfigured();
                    onNotify("success", "GitHub is connected. Loading repositories…");
                    await loadWorkspace();
                  }}
                  onNotify={onNotify}
                />
              ) : (
                <section className="flex flex-col justify-center rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] p-5">
                  <ShieldCheck className="h-6 w-6 text-brand-500" />
                  <h3 className="mt-3 text-sm font-semibold text-[#28243D]">
                    Administrator approval required
                  </h3>
                  <p className="mt-1.5 text-xs leading-5 text-[#77738D]">
                    Only an administrator can store the GitHub access token. Ask a workspace
                    administrator to connect the repository, then reopen this workspace.
                  </p>
                </section>
              )}
            </div>
          </div>
        ) : (
          <div className="flex min-h-0 flex-1">
            <aside className="hidden w-[300px] shrink-0 flex-col border-r border-[#E5E0F5] bg-[#FBFAFF] md:flex">
              <div className="space-y-2 border-b border-[#E5E0F5] p-3">
                <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#77738D]">
                  Repository
                </label>
                <select
                  value={repo}
                  onChange={(event) => void handleRepoChange(event.target.value)}
                  className="field cursor-pointer py-2 text-[11px]"
                  aria-label="Select repository"
                >
                  {repositories.length === 0 && <option value={repo}>{repo}</option>}
                  {repositories.map((item) => (
                    <option key={item.full_name} value={item.full_name}>
                      {item.full_name}
                      {item.configured ? " (configured)" : ""}
                    </option>
                  ))}
                </select>
                <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#77738D]">
                  Branch
                </label>
                <select
                  value={branch}
                  onChange={(event) => void handleBranchChange(event.target.value)}
                  className="field cursor-pointer py-2 text-[11px]"
                  aria-label="Select branch"
                >
                  {branches.length === 0 && <option value={branch}>{branch || "main"}</option>}
                  {branches.map((item) => (
                    <option key={item.name} value={item.name}>
                      {item.name}
                      {item.name === defaultBranch ? " (default)" : ""}
                    </option>
                  ))}
                </select>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#9b97b5]" />
                  <input
                    ref={searchRef}
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") {
                        event.preventDefault();
                        void runSearch();
                      }
                    }}
                    placeholder="Search files by name…"
                    className="field py-2 pl-8 pr-8 text-[11px] [&::-webkit-search-cancel-button]:hidden"
                    aria-label="Search repository files"
                  />
                  {search && (
                    <button
                      type="button"
                      onClick={() => void clearSearch()}
                      className="absolute right-1.5 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-md text-[#77738D] hover:bg-[#FBF9FF] hover:text-[#28243D]"
                      aria-label="Clear file search"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => void (search ? runSearch() : loadFiles(repo, branch, folder))}
                  disabled={browserLoading || searching}
                  className="ghost-button w-full px-2 py-1.5 text-[11px]"
                >
                  {browserLoading || searching ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <Search className="h-3 w-3" />
                  )}
                  {search ? "Search repository" : "Refresh files"}
                </button>
              </div>

              <div className="flex min-h-0 flex-1 flex-col">
                <div className="flex items-center gap-1 border-b border-[#E5E0F5] px-3 py-2 text-[10px] text-[#77738D]">
                  {folder && (
                    <button
                      type="button"
                      onClick={() => void goBack()}
                      className="rounded p-0.5 hover:bg-[#FBF9FF] hover:text-[#28243D]"
                      aria-label="Go to parent folder"
                    >
                      <ArrowLeft className="h-3 w-3" />
                    </button>
                  )}
                  <Folder className="h-3 w-3 shrink-0 text-brand-500" />
                  <span className="truncate" title={folder || "/"}>
                    {search ? `Results in ${currentFolderLabel || "/"}` : `/ ${currentFolderLabel || ""}`}
                  </span>
                </div>

                {browserError && (
                  <div className="m-2 flex items-start gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-2 py-1.5 text-[10px] leading-4 text-rose-700">
                    <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
                    <span>{browserError}</span>
                  </div>
                )}

                <div className="min-h-0 flex-1 overflow-y-auto p-1.5">
                  {browserLoading ? (
                    <div className="flex items-center justify-center gap-2 py-8 text-[11px] text-[#77738D]">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-500" />
                      Loading files…
                    </div>
                  ) : entries.length === 0 ? (
                    <div className="px-3 py-8 text-center text-[11px] leading-5 text-[#9b97b5]">
                      {search
                        ? "No matching source files."
                        : "This folder has no supported source files."}
                    </div>
                  ) : (
                    entries.map((entry) => (
                      <button
                        key={entry.path}
                        type="button"
                        onClick={() => void openEntry(entry)}
                        className={cn(
                          "flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[11px] transition",
                          selectedFile?.path === entry.path
                            ? "bg-[#FBF9FF] font-semibold text-brand-700 shadow-sm"
                            : "text-[#4b4763] hover:bg-[#FBF9FF] hover:text-[#28243D]",
                        )}
                        title={entry.path}
                      >
                        {entry.type === "dir" ? (
                          <Folder className="h-3.5 w-3.5 shrink-0 text-amber-500" />
                        ) : (
                          <FileCode2 className="h-3.5 w-3.5 shrink-0 text-brand-500" />
                        )}
                        <span className="min-w-0 flex-1 truncate">{entry.name}</span>
                        {entry.type === "dir" ? (
                          <ChevronRight className="h-3 w-3 shrink-0 text-[#b9b4cf]" />
                        ) : (
                          <span className="shrink-0 text-[9px] text-[#b9b4cf]">
                            {formatBytes(entry.size_bytes)}
                          </span>
                        )}
                      </button>
                    ))
                  )}
                </div>
              </div>

              <div className="shrink-0 border-t border-[#E5E0F5] p-3">
                <div className="flex items-center justify-between">
                  <p className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-[#77738D]">
                    <GitCommit className="h-3 w-3" />
                    Recent proposals
                  </p>
                  {recentLoading && (
                    <Loader2 className="h-3 w-3 animate-spin text-brand-500" />
                  )}
                </div>
                <div className="mt-1.5 max-h-36 space-y-1 overflow-y-auto">
                  {recent.length === 0 ? (
                    <p className="px-1 py-2 text-[10px] text-[#9b97b5]">
                      No proposals yet for this project.
                    </p>
                  ) : (
                    recent.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => setProposal(item)}
                        className={cn(
                          "w-full rounded-lg px-2 py-1.5 text-left transition hover:bg-[#FBF9FF]",
                          proposal?.id === item.id && "bg-[#FBF9FF] shadow-sm",
                        )}
                      >
                        <span className="flex items-center gap-1 text-[10px] font-medium text-[#4b4763]">
                          <span
                            className={cn(
                              "h-1.5 w-1.5 shrink-0 rounded-full",
                              item.status === "committed"
                                ? "bg-teal-500"
                                : item.status === "rejected"
                                  ? "bg-rose-400"
                                  : item.status === "conflict"
                                    ? "bg-amber-500"
                                    : "bg-brand-400",
                            )}
                          />
                          <span className="truncate">{item.file_path.split("/").pop()}</span>
                        </span>
                        <span className="mt-0.5 block truncate text-[9px] text-[#9b97b5]">
                          {item.status} · {item.base_branch} · +{item.added_lines}/−{item.removed_lines}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              </div>
            </aside>

            <main className="min-w-0 flex-1 overflow-y-auto bg-[#FBF9FF]">
              <div className="mx-auto max-w-5xl px-4 py-4 sm:px-6">
                {fileLoading ? (
                  <div className="flex items-center justify-center gap-2 py-16 text-xs text-[#77738D]">
                    <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
                    Loading source file…
                  </div>
                ) : fileError ? (
                  <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
                    {fileError}
                  </div>
                ) : !selectedFile && !proposal ? (
                  <div className="flex min-h-[440px] flex-col items-center justify-center text-center">
                    <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-[#E5E0F5] bg-[#F0EDFF] text-brand-500">
                      <FileCode2 className="h-6 w-6" />
                    </div>
                    <h3 className="mt-3 text-sm font-semibold text-[#28243D]">
                      Select a source file
                    </h3>
                    <p className="mt-1 max-w-md text-xs leading-5 text-[#77738D]">
                      Browse branches and folders on the left, or search by filename. TechPilot
                      fetches the latest file content directly from GitHub before generating a
                      change.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <section className="rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] p-4 shadow-[0_18px_40px_-32px_rgba(40,36,61,0.2)]">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#77738D]">
                            <FileCode2 className="h-3 w-3 text-brand-500" />
                            {selectedFile?.language ?? proposal?.language}
                          </p>
                          <h3 className="mt-1 truncate text-sm font-semibold text-[#28243D]" title={reviewPath}>
                            {reviewPath}
                          </h3>
                          <p className="mt-0.5 text-[10px] text-[#9b97b5]">
                            {reviewRepo} ·{" "}
                            {reviewRef} ·{" "}
                            {selectedFile
                              ? `${selectedFile.line_count} lines · ${selectedFile.encoding} · ${selectedFile.newline}`
                              : "Stored review"}
                          </p>
                        </div>
                        {codeTargetUrl && (
                          <a
                            href={codeTargetUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="ghost-button px-2.5 py-1.5 text-[10px]"
                          >
                            Open on GitHub
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                      </div>
                    </section>

                    {selectedFile && (
                      <section className="rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF] p-4">
                        <label
                          htmlFor="github-code-instruction"
                          className="flex items-center gap-1.5 text-[11px] font-semibold text-[#28243D]"
                        >
                          <Sparkles className="h-3.5 w-3.5 text-brand-500" />
                          Describe the code change
                        </label>
                        <textarea
                          id="github-code-instruction"
                          value={instruction}
                          onChange={(event) => setInstruction(event.target.value)}
                          rows={3}
                          maxLength={4000}
                          placeholder="Example: Reject negative monthly salaries with a clear ArgumentOutOfRangeException before calculating annual pay."
                          className="field mt-2 resize-y text-xs leading-5"
                        />
                        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                          <p className="text-[10px] leading-4 text-[#9b97b5]">
                            The AI receives the latest file from GitHub. Nothing is written until you
                            approve the diff.
                          </p>
                          <button
                            type="button"
                            onClick={() => void generateProposal()}
                            disabled={generating || instruction.trim().length < 3}
                            className="primary-button px-3 py-2 text-[11px]"
                          >
                            {generating ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Sparkles className="h-3.5 w-3.5" />
                            )}
                            {generating
                              ? "Generating proposal…"
                              : proposal
                                ? "Generate revised proposal"
                                : "Generate proposal"}
                          </button>
                        </div>
                      </section>
                    )}

                    {proposalError && (
                      <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-[11px] leading-5 text-rose-700">
                        <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>{proposalError}</span>
                      </div>
                    )}

                    {proposal && (
                      <section className="overflow-hidden rounded-2xl border border-[#E5E0F5] bg-[#FBF9FF]">
                        <div className="border-b border-[#E5E0F5] px-4 py-3">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div>
                              <div className="flex flex-wrap items-center gap-2">
                                <span
                                  className={cn(
                                    "rounded-full border px-2 py-0.5 text-[9px] font-semibold uppercase tracking-wide",
                                    proposal.status === "committed"
                                      ? "border-teal-200 bg-teal-50 text-teal-700"
                                      : proposal.status === "rejected"
                                        ? "border-rose-200 bg-rose-50 text-rose-700"
                                        : proposal.status === "conflict"
                                          ? "border-amber-200 bg-amber-50 text-amber-700"
                                          : "border-brand-200 bg-brand-50 text-brand-700",
                                  )}
                                >
                                  {proposal.status}
                                </span>
                                <span className="text-[10px] text-[#77738D]">
                                  +{proposal.added_lines} added · −{proposal.removed_lines} removed
                                  {proposal.changed_lines
                                    ? ` · ${proposal.changed_lines} changed`
                                    : ""}
                                </span>
                              </div>
                              <p className="mt-1 text-[11px] leading-5 text-[#4b4763]">
                                {proposal.explanation || "The AI did not provide an explanation."}
                              </p>
                            </div>
                            <div className="flex shrink-0 items-center gap-1.5">
                              <span className="inline-flex items-center gap-1 rounded-md bg-[#F6F4FC] px-1.5 py-1 text-[9px] text-[#77738D]">
                                <ShieldCheck className="h-3 w-3" />
                                {proposal.encoding} · {proposal.newline}
                              </span>
                            </div>
                          </div>

                          {proposal.change_summary.length > 0 && (
                            <ul className="mt-2 grid gap-1 sm:grid-cols-2">
                              {proposal.change_summary.map((item) => (
                                <li
                                  key={item}
                                  className="flex items-start gap-1.5 text-[10px] leading-4 text-[#4b4763]"
                                >
                                  <Check className="mt-0.5 h-3 w-3 shrink-0 text-teal-600" />
                                  <span>{item}</span>
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>

                        {proposal.status === "conflict" && proposal.conflict_detail && (
                          <div className="flex items-start gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2.5 text-[11px] leading-5 text-amber-900">
                            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                            <span>{proposal.conflict_detail}</span>
                          </div>
                        )}

                        <div className="flex items-center gap-1 border-b border-[#E5E0F5] px-3 py-2">
                          {(
                            [
                              ["diff", "Changes"],
                              ["original", "Original"],
                              ["proposed", "Proposed"],
                            ] as const
                          ).map(([id, label]) => (
                            <button
                              key={id}
                              type="button"
                              onClick={() => setReviewTab(id)}
                              className={cn(
                                "rounded-lg px-2.5 py-1 text-[10px] font-medium transition",
                                reviewTab === id
                                  ? "bg-[#F0EDFF] text-brand-700"
                                  : "text-[#77738D] hover:bg-[#F8F7FF] hover:text-[#28243D]",
                              )}
                            >
                              {label}
                            </button>
                          ))}
                          <span className="ml-auto hidden text-[9px] text-[#9b97b5] sm:block">
                            {proposal.repo_full_name}@{proposal.base_branch}
                          </span>
                        </div>
                        <div className="p-3">
                          <CodeView
                            value={
                              reviewTab === "diff"
                                ? proposal.diff
                                : reviewTab === "original"
                                  ? proposal.original_content
                                  : proposal.proposed_content
                            }
                            variant={reviewTab}
                          />
                        </div>

                        <div className="border-t border-[#E5E0F5] px-4 py-3">
                          <div className="flex items-center justify-between gap-2">
                            <h4 className="text-[10px] font-semibold uppercase tracking-wider text-[#77738D]">
                              Validation
                            </h4>
                            <button
                              type="button"
                              onClick={() => void validateProposal()}
                              disabled={validating || !pending}
                              className="ghost-button px-2 py-1 text-[10px]"
                            >
                              {validating ? (
                                <Loader2 className="h-3 w-3 animate-spin" />
                              ) : (
                                <ShieldCheck className="h-3 w-3" />
                              )}
                              Run checks
                            </button>
                          </div>
                          {proposal.validation_results.length === 0 ? (
                            <p className="mt-2 text-[10px] text-[#9b97b5]">
                              No validation has run for this proposal.
                            </p>
                          ) : (
                            <div className="mt-2 space-y-1.5">
                              {proposal.validation_results.map((item) => (
                                <div
                                  key={`${item.name}-${item.detail}`}
                                  className={cn(
                                    "flex items-start gap-2 rounded-lg border px-2.5 py-1.5",
                                    validationClasses(item.status),
                                  )}
                                >
                                  <span className="mt-0.5 shrink-0">
                                    {validationIcon(item.status)}
                                  </span>
                                  <div className="min-w-0 flex-1">
                                    <p className="text-[10px] font-semibold text-[#28243D]">
                                      {item.name}{" "}
                                      <span className="font-normal uppercase tracking-wide text-[#77738D]">
                                        {item.status}
                                      </span>
                                    </p>
                                    <p className="mt-0.5 text-[10px] leading-4 text-[#77738D]">
                                      {item.detail}
                                    </p>
                                    {item.command && (
                                      <code className="mt-1 inline-block rounded bg-[#FBF9FF]/80 px-1 py-0.5 text-[9px] text-[#4b4763]">
                                        {item.command}
                                      </code>
                                    )}
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                          {hasFailingValidation && (
                            <p className="mt-2 flex items-center gap-1.5 text-[10px] text-rose-700">
                              <AlertTriangle className="h-3 w-3" />
                              Validation failures do not block commit, but must be reviewed first.
                            </p>
                          )}
                        </div>

                        {pending && (
                          <div className="border-t border-[#E5E0F5] bg-[#FBFAFF] px-4 py-3">
                            {!showReject ? (
                              <div className="space-y-3">
                                <div>
                                  <label
                                    htmlFor="github-commit-message"
                                    className="mb-1 block text-[10px] font-semibold text-[#4b4763]"
                                  >
                                    Commit message
                                  </label>
                                  <input
                                    id="github-commit-message"
                                    value={commitMessage}
                                    onChange={(event) => setCommitMessage(event.target.value)}
                                    maxLength={240}
                                    placeholder="Describe the approved change"
                                    className="field py-2 text-[11px]"
                                  />
                                </div>
                                <label className="flex cursor-pointer items-start gap-2 text-[10px] leading-4 text-[#4b4763]">
                                  <input
                                    type="checkbox"
                                    checked={createPr}
                                    onChange={(event) => setCreatePr(event.target.checked)}
                                    className="mt-0.5 h-3 w-3 accent-brand-500"
                                  />
                                  Open a pull request from the feature branch after committing
                                </label>
                                <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-2 text-[10px] leading-4 text-amber-900">
                                  <input
                                    type="checkbox"
                                    checked={approvalChecked}
                                    onChange={(event) => setApprovalChecked(event.target.checked)}
                                    className="mt-0.5 h-3 w-3 accent-amber-600"
                                  />
                                  <span>
                                    I reviewed the diff and approve creating a feature branch and
                                    commit. The base branch{" "}
                                    <strong>{proposal.base_branch}</strong> will not be modified
                                    directly.
                                  </span>
                                </label>
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <button
                                    type="button"
                                    onClick={() => setShowReject(true)}
                                    className="ghost-button px-2.5 py-1.5 text-[10px] text-rose-600 hover:bg-rose-50"
                                  >
                                    <XCircle className="h-3 w-3" />
                                    Reject proposal
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => void commitProposal()}
                                    disabled={!approvalChecked || committing || hasFailingValidation}
                                    className="primary-button px-3 py-2 text-[11px]"
                                  >
                                    {committing ? (
                                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                    ) : (
                                      <GitBranch className="h-3.5 w-3.5" />
                                    )}
                                    {committing ? "Committing…" : "Create feature branch & commit"}
                                  </button>
                                </div>
                                {hasFailingValidation && (
                                  <p className="text-[10px] text-rose-700">
                                    Fix validation failures or reject this proposal before
                                    committing.
                                  </p>
                                )}
                              </div>
                            ) : (
                              <div>
                                <label
                                  htmlFor="github-reject-reason"
                                  className="mb-1 block text-[10px] font-semibold text-[#4b4763]"
                                >
                                  Why are you rejecting this proposal?
                                </label>
                                <textarea
                                  id="github-reject-reason"
                                  value={rejectReason}
                                  onChange={(event) => setRejectReason(event.target.value)}
                                  rows={2}
                                  maxLength={1000}
                                  className="field resize-y text-[11px]"
                                  placeholder="Explain what should change in the next proposal."
                                />
                                <div className="mt-2 flex justify-end gap-2">
                                  <button
                                    type="button"
                                    onClick={() => setShowReject(false)}
                                    className="ghost-button px-2.5 py-1.5 text-[10px]"
                                  >
                                    Cancel
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => void rejectProposal()}
                                    disabled={reviewing}
                                    className="inline-flex items-center gap-1 rounded-xl bg-rose-500 px-3 py-1.5 text-[10px] font-semibold text-white transition hover:bg-rose-400 disabled:opacity-50"
                                  >
                                    {reviewing && <Loader2 className="h-3 w-3 animate-spin" />}
                                    Confirm rejection
                                  </button>
                                </div>
                              </div>
                            )}
                          </div>
                        )}

                        {proposal.status === "committed" && (
                          <div className="border-t border-teal-200 bg-teal-50/70 px-4 py-3">
                            <p className="flex items-center gap-1.5 text-[11px] font-semibold text-teal-800">
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Committed to a feature branch
                            </p>
                            <dl className="mt-2 space-y-1 text-[10px] text-teal-900/80">
                              <div className="flex flex-wrap gap-1">
                                <dt className="font-medium">Branch:</dt>
                                <dd className="font-mono">{proposal.feature_branch}</dd>
                              </div>
                              <div className="flex flex-wrap gap-1">
                                <dt className="font-medium">Commit:</dt>
                                <dd className="font-mono">{proposal.commit_sha?.slice(0, 12)}</dd>
                                {proposal.commit_url && (
                                  <a
                                    href={proposal.commit_url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex items-center gap-0.5 underline"
                                  >
                                    View commit
                                    <ExternalLink className="h-2.5 w-2.5" />
                                  </a>
                                )}
                              </div>
                              {proposal.file_url && (
                                <div className="flex flex-wrap items-center gap-1">
                                  <dt className="font-medium">File:</dt>
                                  <a
                                    href={proposal.file_url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex items-center gap-0.5 underline"
                                  >
                                    View updated file
                                    <ExternalLink className="h-2.5 w-2.5" />
                                  </a>
                                </div>
                              )}
                              {proposal.pr_url && (
                                <div className="flex flex-wrap items-center gap-1">
                                  <dt className="font-medium">Pull request:</dt>
                                  <a
                                    href={proposal.pr_url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex items-center gap-0.5 underline"
                                  >
                                    #{proposal.pr_number} {proposal.pr_url}
                                    <ExternalLink className="h-2.5 w-2.5" />
                                  </a>
                                </div>
                              )}
                              {proposal.pr_error && (
                                <div className="flex items-start gap-1 text-amber-800">
                                  <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                                  <span>{proposal.pr_error}</span>
                                </div>
                              )}
                            </dl>
                          </div>
                        )}

                        {proposal.status === "rejected" && (
                          <div className="border-t border-rose-200 bg-rose-50 px-4 py-3 text-[10px] text-rose-800">
                            <p className="flex items-center gap-1.5 font-semibold">
                              <XCircle className="h-3.5 w-3.5" />
                              This proposal was rejected. No code was committed.
                            </p>
                            {proposal.review_note && (
                              <p className="mt-1 leading-4">{proposal.review_note}</p>
                            )}
                          </div>
                        )}
                      </section>
                    )}
                  </div>
                )}
              </div>
            </main>
          </div>
        )}
      </div>
    </div>
  );
}
