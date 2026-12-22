import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Code2,
  ExternalLink,
  FileCode2,
  Folder,
  FolderGit2,
  FolderOpen,
  GitBranch,
  Github,
  History,
  KeyRound,
  Loader2,
  MinusCircle,
  Pencil,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  X,
  XCircle,
} from "lucide-react";
import type {
  CodingAgentChangeInfo,
  CodingAgentConnectionInfo,
  CodingAgentEditProposalInfo,
  CodingAgentExportPreview,
  CodingAgentExportResult,
  CodingAgentFileInfo,
  CodingAgentFileResponse,
  CodingAgentHistoryItem,
  CodingAgentWorkspaceInfo,
  GitHubBranchInfo,
  GitHubRepositoryInfo,
  GitHubValidationCheck,
} from "../../types";
import { api, getErrorMessage } from "../../lib/api";
import { formatBytes, formatRelative } from "../../lib/format";
import { cn } from "../../lib/utils";
import "./coding-agent.css";

interface Props {
  onExit: () => void;
  onNotify: (kind: "success" | "error" | "info", message: string) => void;
}

const OPERATION_LABELS: Record<string, string> = {
  repo_import: "Repository imported",
  "edit.proposed": "Edit proposed",
  "edit.applied": "Edit applied",
  "edit.rejected": "Edit rejected",
  "export.previewed": "Export previewed",
  "export.pushed": "Changes pushed",
  "export.rejected": "Export rejected",
};

function repoName(fullName: string): string {
  return fullName.split("/").slice(-1)[0] || fullName;
}

function CodeBlock({ content }: { content: string }) {
  const lines = content.replace(/\n$/, "").split("\n");
  return (
    <pre className="cod-code" aria-label="Workspace file content">
      {lines.map((line, index) => (
        <span className="cod-code-line" key={index}>
          <span className="cod-line-no">{index + 1}</span>
          <span className="cod-line-text">{line || " "}</span>
        </span>
      ))}
    </pre>
  );
}

function DiffBox({ diff }: { diff: string }) {
  if (!diff.trim()) {
    return <p className="text-[11px] text-[#77738D]">No diff available.</p>;
  }
  const lines = diff.replace(/\n$/, "").split("\n");
  return (
    <pre className="cod-diff" aria-label="Proposed diff">
      {lines.map((line, index) => {
        let tone = "";
        if (line.startsWith("+++") || line.startsWith("---")) tone = " cod-diff-file";
        else if (line.startsWith("@@")) tone = " cod-diff-hunk";
        else if (line.startsWith("+")) tone = " cod-diff-add";
        else if (line.startsWith("-")) tone = " cod-diff-del";
        return (
          <span className={`cod-diff-line${tone}`} key={index}>
            {line || " "}
          </span>
        );
      })}
    </pre>
  );
}

function ValidationList({ checks }: { checks: GitHubValidationCheck[] }) {
  if (checks.length === 0) return null;
  return (
    <ul className="space-y-1">
      {checks.map((check, index) => {
        const tone =
          check.status === "passed"
            ? "text-teal-600"
            : check.status === "failed"
              ? "text-rose-600"
              : check.status === "warning"
                ? "text-amber-600"
                : "text-slate-400";
        const icon =
          check.status === "passed" ? (
            <CheckCircle2 className="h-3.5 w-3.5" />
          ) : check.status === "failed" ? (
            <XCircle className="h-3.5 w-3.5" />
          ) : check.status === "warning" ? (
            <AlertTriangle className="h-3.5 w-3.5" />
          ) : (
            <MinusCircle className="h-3.5 w-3.5" />
          );
        return (
          <li className="flex items-start gap-1.5 text-[11px] leading-4" key={`${check.name}-${index}`}>
            <span className={cn("mt-0.5 shrink-0", tone)}>{icon}</span>
            <span className="min-w-0">
              <strong className="font-semibold text-[#28243D]">{check.name}</strong>
              <span className="text-[#77738D]"> · {check.detail}</span>
              {check.command ? (
                <code className="ml-1 rounded bg-[#F6F4FC] px-1 py-0.5 text-[10px] text-[#5b5675]">
                  {check.command}
                </code>
              ) : null}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function StatusBadge({
  status,
  kind,
}: {
  status: "proposed" | "applied" | "rejected";
  kind?: string;
}) {
  const tone =
    status === "applied"
      ? "border-teal-200 bg-teal-50 text-teal-700"
      : status === "rejected"
        ? "border-rose-200 bg-rose-50 text-rose-700"
        : "border-amber-200 bg-amber-50 text-amber-700";
  const label =
    status === "applied"
      ? kind === "export"
        ? "Pushed"
        : "Applied"
      : status === "rejected"
        ? "Rejected"
        : "Awaiting approval";
  return (
    <span className={cn("inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold", tone)}>
      {label}
    </span>
  );
}

export default function CodingAgentWorkspace({ onExit, onNotify }: Props) {
  const [connection, setConnection] = useState<CodingAgentConnectionInfo | null>(null);
  const [workspaces, setWorkspaces] = useState<CodingAgentWorkspaceInfo[]>([]);
  const [history, setHistory] = useState<CodingAgentHistoryItem[]>([]);
  const [activeWorkspace, setActiveWorkspace] = useState<CodingAgentWorkspaceInfo | null>(null);
  const [files, setFiles] = useState<CodingAgentFileInfo[]>([]);
  const [fileSearch, setFileSearch] = useState("");
  const [collapsedFolders, setCollapsedFolders] = useState<string[]>([]);
  const [activeFile, setActiveFile] = useState<CodingAgentFileResponse | null>(null);
  const [editMode, setEditMode] = useState<"ai" | "manual">("ai");
  const [instruction, setInstruction] = useState("");
  const [manualContent, setManualContent] = useState("");
  const [editProposal, setEditProposal] = useState<CodingAgentEditProposalInfo | null>(null);
  const [exportPreview, setExportPreview] = useState<CodingAgentExportPreview | null>(null);
  const [exportResult, setExportResult] = useState<CodingAgentExportResult | null>(null);
  const [commitMessage, setCommitMessage] = useState("");
  const [exportBranch, setExportBranch] = useState("");
  const [createPr, setCreatePr] = useState(true);
  const [connectionOpen, setConnectionOpen] = useState(false);
  const [tokenInput, setTokenInput] = useState("");
  const [repoInput, setRepoInput] = useState("");
  const [branchInput, setBranchInput] = useState("");
  const [repos, setRepos] = useState<GitHubRepositoryInfo[]>([]);
  const [branches, setBranches] = useState<GitHubBranchInfo[]>([]);
  const [importRepo, setImportRepo] = useState("");
  const [importBranch, setImportBranch] = useState("main");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const working = busy !== null;
  const tokenReady = Boolean(connection?.token_configured);

  const reportError = (err: unknown) => {
    const message = getErrorMessage(err);
    setError(message);
    onNotify("error", message);
  };

  const refreshHistory = async () => {
    const result = await api.codingAgentHistory();
    setHistory(result.items);
  };

  const refreshWorkspaces = async () => {
    const result = await api.codingAgentWorkspaces();
    setWorkspaces(result.items);
    return result.items;
  };

  const applyFile = (data: CodingAgentFileResponse) => {
    setActiveFile(data);
    setManualContent(data.content);
    setInstruction("");
    setEditMode("ai");
  };

  const loadWorkspace = async (workspace: CodingAgentWorkspaceInfo) => {
    setActiveWorkspace(workspace);
    setActiveFile(null);
    setFiles([]);
    setFileSearch("");
    setCollapsedFolders([]);
    setInstruction("");
    setManualContent("");
    setEditMode("ai");
    setEditProposal(null);
    setExportPreview(null);
    setExportResult(null);
    setCommitMessage("");
    setExportBranch(`workpilot/coding-agent-${workspace.id.slice(0, 8)}`);
    setBusy("files");
    try {
      const listed = await api.codingAgentFiles(workspace.id);
      setFiles(listed.items);
      if (listed.items.length > 0) {
        const firstFile = await api.codingAgentFile(workspace.id, listed.items[0].path);
        applyFile(firstFile);
      }
      setError(null);
    } catch (loadError) {
      reportError(loadError);
    } finally {
      setBusy(null);
    }
  };

  useEffect(() => {
    let cancelled = false;
    const init = async () => {
      setBusy("init");
      try {
        const [conn, listed, hist] = await Promise.all([
          api.codingAgentConnection(),
          api.codingAgentWorkspaces(),
          api.codingAgentHistory(),
        ]);
        if (cancelled) return;
        setConnection(conn);
        setWorkspaces(listed.items);
        setHistory(hist.items);
        const nextRepo = conn.repo_full_name ?? "";
        const nextBranch = conn.branch ?? "main";
        setImportRepo(nextRepo);
        setImportBranch(nextBranch);
        setRepoInput(nextRepo);
        setBranchInput(nextBranch);
        setConnectionOpen(!conn.token_configured);
        if (listed.items.length > 0) {
          await loadWorkspace(listed.items[0]);
        }
      } catch (loadError) {
        if (!cancelled) setError(getErrorMessage(loadError));
      } finally {
        if (!cancelled) setBusy(null);
      }
    };
    void init();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const refreshAll = async () => {
    if (working) return;
    setBusy("refresh");
    try {
      const conn = await api.codingAgentConnection();
      setConnection(conn);
      const listed = await refreshWorkspaces();
      await refreshHistory();
      if (activeWorkspace) {
        const fresh = listed.find((item) => item.id === activeWorkspace.id);
        if (fresh) {
          setActiveWorkspace(fresh);
          const listedFiles = await api.codingAgentFiles(fresh.id);
          setFiles(listedFiles.items);
        }
      }
      setError(null);
      onNotify("success", "Coding Agent workspace refreshed.");
    } catch (refreshError) {
      reportError(refreshError);
    } finally {
      setBusy(null);
    }
  };

  const saveConnection = async () => {
    if (working) return;
    const token = tokenInput.trim();
    const repo = repoInput.trim();
    const branch = branchInput.trim();
    if (!token && !repo && !branch) {
      setError("Enter a GitHub access token or repository details to save.");
      return;
    }
    setBusy("connection");
    try {
      const saved = await api.saveCodingAgentConnection({
        token: token || undefined,
        repo_full_name: repo || undefined,
        branch: branch || undefined,
      });
      setConnection(saved);
      setTokenInput("");
      setImportRepo(saved.repo_full_name ?? importRepo);
      setImportBranch(saved.branch ?? importBranch);
      setError(null);
      onNotify("success", saved.token_configured ? "GitHub connection saved securely." : "Connection details updated.");
      setConnectionOpen(false);
      if (saved.token_configured) {
        try {
          const result = await api.codingAgentRepos();
          setRepos(result.items);
        } catch {
          // Repository listing is optional; keep the saved connection.
        }
      }
    } catch (saveError) {
      reportError(saveError);
    } finally {
      setBusy(null);
    }
  };

  const loadRepos = async () => {
    if (working) return;
    setBusy("repos");
    try {
      const result = await api.codingAgentRepos();
      setRepos(result.items);
      if (!importRepo.trim()) {
        const preferred =
          result.items.find((item) => item.full_name === result.configured_repo) ?? result.items[0];
        if (preferred) {
          setImportRepo(preferred.full_name);
          setImportBranch(preferred.default_branch || "main");
        }
      }
      setError(null);
      onNotify("info", `Loaded ${result.total} GitHub repositories.`);
    } catch (repoError) {
      reportError(repoError);
    } finally {
      setBusy(null);
    }
  };

  const loadBranches = async () => {
    if (working) return;
    const repo = importRepo.trim();
    if (!repo) {
      setError("Enter an owner/repository first.");
      return;
    }
    setBusy("branches");
    try {
      const result = await api.codingAgentBranches(repo);
      setBranches(result.items);
      if (!result.items.some((item) => item.name === importBranch)) {
        setImportBranch(result.default_branch || result.items[0]?.name || importBranch);
      }
      setError(null);
      onNotify("info", `Loaded ${result.total} branches for ${repo}.`);
    } catch (branchError) {
      reportError(branchError);
    } finally {
      setBusy(null);
    }
  };

  const handleImport = async () => {
    if (working) return;
    const repo = importRepo.trim();
    const branch = importBranch.trim() || "main";
    if (!repo) {
      setError("Enter a repository in owner/name format.");
      return;
    }
    setBusy("import");
    try {
      const response = await api.codingAgentImport({ repo_full_name: repo, branch });
      setError(null);
      onNotify("success", response.message);
      await refreshWorkspaces();
      await refreshHistory();
      if (response.workspace) {
        await loadWorkspace(response.workspace);
      }
    } catch (importError) {
      reportError(importError);
    } finally {
      setBusy(null);
    }
  };

  const openFile = async (path: string) => {
    if (!activeWorkspace || working) return;
    setBusy("file");
    try {
      const data = await api.codingAgentFile(activeWorkspace.id, path);
      applyFile(data);
      setError(null);
    } catch (fileError) {
      reportError(fileError);
    } finally {
      setBusy(null);
    }
  };

  const proposeAiEdit = async () => {
    if (!activeWorkspace || !activeFile || working) return;
    const prompt = instruction.trim();
    if (prompt.length < 3) {
      setError("Describe the code change in at least 3 characters.");
      return;
    }
    setBusy("edit");
    try {
      const response = await api.codingAgentProposeEdit(activeWorkspace.id, {
        path: activeFile.path,
        instruction: prompt,
      });
      setEditProposal(response.edit ?? null);
      setExportResult(null);
      setError(null);
      onNotify("info", response.message);
      await refreshHistory();
    } catch (editError) {
      reportError(editError);
    } finally {
      setBusy(null);
    }
  };

  const proposeManualEdit = async () => {
    if (!activeWorkspace || !activeFile || working) return;
    if (manualContent === activeFile.content) {
      setError("The proposed content is identical to the current workspace file.");
      return;
    }
    setBusy("edit");
    try {
      const response = await api.codingAgentProposeEdit(activeWorkspace.id, {
        path: activeFile.path,
        proposed_content: manualContent,
        instruction: "Manual code edit",
        explanation: "Manual code edit proposed for review.",
      });
      setEditProposal(response.edit ?? null);
      setExportResult(null);
      setError(null);
      onNotify("info", response.message);
      await refreshHistory();
    } catch (editError) {
      reportError(editError);
    } finally {
      setBusy(null);
    }
  };

  const approveEdit = async () => {
    if (!editProposal || working) return;
    setBusy("approve-edit");
    try {
      const response = await api.codingAgentApprove(editProposal.id);
      setEditProposal(response.edit ?? null);
      const workspaceId = response.workspace?.id ?? activeWorkspace?.id;
      if (response.workspace) setActiveWorkspace(response.workspace);
      if (response.file && activeFile && response.file.path === activeFile.path) {
        applyFile(response.file);
      }
      if (workspaceId) {
        const listed = await api.codingAgentFiles(workspaceId);
        setFiles(listed.items);
      }
      await refreshWorkspaces();
      await refreshHistory();
      setError(null);
      onNotify("success", response.message);
    } catch (approveError) {
      reportError(approveError);
    } finally {
      setBusy(null);
    }
  };

  const rejectEdit = async () => {
    if (!editProposal || working) return;
    setBusy("reject-edit");
    try {
      const response = await api.codingAgentReject(editProposal.id);
      setEditProposal(response.edit ?? null);
      await refreshHistory();
      setError(null);
      onNotify("info", response.message);
    } catch (rejectError) {
      reportError(rejectError);
    } finally {
      setBusy(null);
    }
  };

  const previewExport = async () => {
    if (!activeWorkspace || working) return;
    const branch = exportBranch.trim();
    if (!branch) {
      setError("Specify an export branch for the feature changes.");
      return;
    }
    if (branch === activeWorkspace.branch) {
      setError("The export branch must be different from the imported base branch.");
      return;
    }
    setBusy("export-preview");
    try {
      const response = await api.codingAgentPreviewExport(activeWorkspace.id, {
        commit_message: commitMessage.trim() || undefined,
        branch,
        create_pull_request: createPr,
      });
      setExportResult(null);
      setExportPreview(response.export_preview ?? null);
      setError(null);
      onNotify("info", response.message);
      await refreshHistory();
    } catch (previewError) {
      reportError(previewError);
    } finally {
      setBusy(null);
    }
  };

  const approveExport = async () => {
    if (!exportPreview?.approval_id || working) return;
    setBusy("approve-export");
    try {
      const response = await api.codingAgentApprove(exportPreview.approval_id);
      setExportPreview(null);
      setExportResult(response.export_result ?? null);
      const workspaceId = response.workspace?.id ?? activeWorkspace?.id;
      if (response.workspace) setActiveWorkspace(response.workspace);
      if (workspaceId) {
        const listed = await api.codingAgentFiles(workspaceId);
        setFiles(listed.items);
        if (activeFile) {
          try {
            const refreshed = await api.codingAgentFile(workspaceId, activeFile.path);
            applyFile(refreshed);
          } catch {
            // Active file may have been renamed or removed remotely.
          }
        }
      }
      await refreshWorkspaces();
      await refreshHistory();
      setError(null);
      onNotify("success", response.message);
    } catch (exportError) {
      reportError(exportError);
    } finally {
      setBusy(null);
    }
  };

  const rejectExport = async () => {
    if (!exportPreview?.approval_id || working) return;
    setBusy("reject-export");
    try {
      const response = await api.codingAgentReject(exportPreview.approval_id);
      setExportPreview(null);
      await refreshHistory();
      setError(null);
      onNotify("info", response.message);
    } catch (rejectError) {
      reportError(rejectError);
    } finally {
      setBusy(null);
    }
  };

  const visibleFiles = files.filter((item) => {
    const query = fileSearch.trim().toLowerCase();
    return !query || item.path.toLowerCase().includes(query);
  });

  const visibleFileGroups = useMemo(() => {
    const repoGroup = "__repo__";
    const groups = new Map<string, CodingAgentFileInfo[]>();
    for (const item of visibleFiles) {
      const slash = item.path.lastIndexOf("/");
      let folder = slash >= 0 ? item.path.slice(0, slash) : "";
      if (!folder) {
        if (/^rfc[-_\s]?/i.test(item.name) || /\brfc\b/i.test(item.name)) folder = "RFC";
        else if (/design/i.test(item.name)) folder = "Design";
        else folder = repoGroup;
      }
      const existing = groups.get(folder);
      if (existing) existing.push(item);
      else groups.set(folder, [item]);
    }
    return Array.from(groups.entries())
      .sort(([left], [right]) => {
        if (left === repoGroup) return 1;
        if (right === repoGroup) return -1;
        return left.localeCompare(right);
      })
      .map(([folder, items]) => {
        const isRepo = folder === repoGroup;
        const label = isRepo
          ? repoName(activeWorkspace?.repo_full_name ?? "") || "Repository"
          : folder.split("/").filter(Boolean).pop() ?? folder;
        return {
          folder,
          label,
          tag: isRepo ? "Repo" : label,
          isRepo,
          items: items.slice().sort((a, b) => a.name.localeCompare(b.name)),
        };
      });
  }, [visibleFiles, activeWorkspace?.repo_full_name]);

  const toggleFolder = (folder: string) => {
    setCollapsedFolders((current) =>
      current.includes(folder) ? current.filter((item) => item !== folder) : [...current, folder],
    );
  };

  const renderFileItem = (item: CodingAgentFileInfo) => {
    const active = item.path === activeFile?.path;
    return (
      <button
        type="button"
        key={item.path}
        onClick={() => void openFile(item.path)}
        disabled={working && !active}
        title={item.path}
        className={cn(
          "flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left transition",
          active
            ? "bg-[#FBF9FF] text-[#28243D] shadow-sm ring-1 ring-[#d8ceff]"
            : "text-[#4b4763] hover:bg-[#FBF9FF]/70",
        )}
      >
        <FileCode2 className={cn("h-3.5 w-3.5 shrink-0", active ? "text-blue-600" : "text-[#9b97b5]")} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[12px] font-medium">{item.name}</span>
          <span className="block truncate text-[10px] text-[#9b97b5]">{item.path}</span>
        </span>
        {item.changed ? (
          <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-amber-500" title="Locally modified" />
        ) : null}
      </button>
    );
  };

  const changeLabel = (item: CodingAgentChangeInfo) =>
    item.status === "added" ? "added" : item.status === "deleted" ? "deleted" : "modified";

  return (
    <div className="cod-app flex h-full min-h-0 flex-col text-[#28243D]">
      <header className="flex flex-none items-center justify-between gap-4 border-b border-[#E5E0F5] bg-[#FBF9FF]/85 px-5 py-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#F0EDFF] text-blue-600">
            <Code2 className="h-[18px] w-[18px]" />
          </span>
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-blue-600">
              Code workspace
            </p>
            <h1 className="truncate text-base font-semibold tracking-tight text-[#28243D]">
              Coding Agent
            </h1>
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-2 text-[11px]">
          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-medium",
              tokenReady
                ? "border-teal-200 bg-teal-50 text-teal-700"
                : "border-amber-200 bg-amber-50 text-amber-700",
            )}
          >
            <span className={cn("h-1.5 w-1.5 rounded-full", tokenReady ? "bg-teal-500" : "bg-amber-500")} />
            {tokenReady ? "GitHub connected" : "GitHub token needed"}
          </span>
          {connection?.demo_mode ? (
            <span className="rounded-full border border-[#E5E0F5] bg-[#F6F4FC] px-2.5 py-1 font-medium text-[#77738D]">
              Demo mode
            </span>
          ) : null}
          <button
            type="button"
            className="cod-ghost"
            onClick={() => void refreshAll()}
            disabled={working}
          >
            {busy === "refresh" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            Refresh
          </button>
          <button type="button" className="cod-ghost" onClick={onExit}>
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to chat
          </button>
        </div>
      </header>

      <div className="cod-workbench">
        <aside className="cod-sidebar">
          <div className="cod-side-section">
            <button
              type="button"
              className="cod-section-head"
              onClick={() => setConnectionOpen((value) => !value)}
              aria-expanded={connectionOpen}
            >
              <span className="flex items-center gap-2">
                <KeyRound className="h-3.5 w-3.5 text-blue-600" />
                GitHub connection
              </span>
              {tokenReady ? (
                <CheckCircle2 className="h-3.5 w-3.5 text-teal-600" />
              ) : (
                <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
              )}
            </button>
            {connectionOpen ? (
              <div className="mt-2 space-y-2">
                <input
                  type="password"
                  className="cod-input"
                  placeholder={
                    tokenReady
                      ? "Token stored — enter a new token to replace"
                      : "GitHub personal access token"
                  }
                  value={tokenInput}
                  onChange={(event) => setTokenInput(event.target.value)}
                  autoComplete="off"
                  aria-label="GitHub access token"
                />
                <input
                  className="cod-input"
                  placeholder="owner/repo (optional)"
                  value={repoInput}
                  onChange={(event) => setRepoInput(event.target.value)}
                  aria-label="Default repository"
                />
                <input
                  className="cod-input"
                  placeholder="Branch (optional)"
                  value={branchInput}
                  onChange={(event) => setBranchInput(event.target.value)}
                  aria-label="Default branch"
                />
                <button
                  type="button"
                  className="cod-primary w-full"
                  onClick={() => void saveConnection()}
                  disabled={working || (!tokenInput.trim() && !repoInput.trim() && !branchInput.trim())}
                >
                  {busy === "connection" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ShieldCheck className="h-3.5 w-3.5" />}
                  Save connection
                </button>
                <p className="text-[10px] leading-4 text-[#77738D]">
                  The token is encrypted at rest and never shown again. Imported code stays local until you approve an export.
                </p>
              </div>
            ) : null}
          </div>

          <div className="cod-side-section">
            <div className="cod-section-head static cursor-default">
              <span className="flex items-center gap-2">
                <Github className="h-3.5 w-3.5 text-blue-600" />
                Import from GitHub
              </span>
            </div>
            <div className="mt-2 space-y-2">
              <input
                className="cod-input"
                placeholder="owner/repo"
                value={importRepo}
                list="coding-agent-repos"
                onChange={(event) => {
                  const value = event.target.value;
                  setImportRepo(value);
                  const matched = repos.find((item) => item.full_name === value);
                  if (matched?.default_branch) setImportBranch(matched.default_branch);
                }}
                aria-label="Repository to import"
              />
              <datalist id="coding-agent-repos">
                {repos.map((repo) => (
                  <option key={repo.full_name} value={repo.full_name}>
                    {repo.name}
                  </option>
                ))}
              </datalist>
              <input
                className="cod-input"
                placeholder="branch"
                value={importBranch}
                list="coding-agent-branches"
                onChange={(event) => setImportBranch(event.target.value)}
                aria-label="Branch to import"
              />
              <datalist id="coding-agent-branches">
                {branches.map((branch) => (
                  <option key={branch.name} value={branch.name}>
                    {branch.name}
                  </option>
                ))}
              </datalist>
              <div className="flex gap-2">
                <button
                  type="button"
                  className="cod-ghost flex-1 justify-center"
                  onClick={() => void loadRepos()}
                  disabled={working || !tokenReady}
                  title={tokenReady ? "Load repositories from GitHub" : "Connect a GitHub token first"}
                >
                  {busy === "repos" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  Repos
                </button>
                <button
                  type="button"
                  className="cod-ghost flex-1 justify-center"
                  onClick={() => void loadBranches()}
                  disabled={working || !tokenReady}
                  title={tokenReady ? "Load branches for the repository" : "Connect a GitHub token first"}
                >
                  {busy === "branches" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <GitBranch className="h-3.5 w-3.5" />}
                  Branches
                </button>
              </div>
              <button
                type="button"
                className="cod-primary w-full"
                onClick={() => void handleImport()}
                disabled={working || !tokenReady || !importRepo.trim()}
              >
                {busy === "import" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FolderGit2 className="h-3.5 w-3.5" />}
                Import repository
              </button>
              {!tokenReady ? (
                <p className="text-[10px] leading-4 text-amber-700">
                  Add a GitHub token above to enable repository import and export.
                </p>
              ) : null}
            </div>
          </div>

          <div className="cod-side-section">
            <div className="cod-section-head static cursor-default">
              <span className="flex items-center gap-2">
                <FolderGit2 className="h-3.5 w-3.5 text-blue-600" />
                Workspaces
              </span>
              <span className="cod-count">{workspaces.length}</span>
            </div>
            <div className="mt-2 space-y-1">
              {workspaces.length === 0 ? (
                <p className="px-1 py-2 text-[11px] leading-4 text-[#77738D]">
                  No imported workspaces yet. Import a repository to begin.
                </p>
              ) : (
                workspaces.map((item) => {
                  const active = item.id === activeWorkspace?.id;
                  return (
                    <button
                      type="button"
                      key={item.id}
                      onClick={() => {
                        if (!active) void loadWorkspace(item);
                      }}
                      disabled={working && !active}
                      className={cn(
                        "flex w-full items-start gap-2 rounded-lg border px-2 py-1.5 text-left transition",
                        active
                          ? "border-[#d8ceff] bg-[#FBF9FF] shadow-[0_8px_20px_-16px_rgba(115,87,232,0.8)]"
                          : "border-transparent hover:border-[#E5E0F5] hover:bg-[#FBF9FF]",
                      )}
                    >
                      <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-[#F0EDFF] text-blue-600">
                        <FileCode2 className="h-3.5 w-3.5" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[12px] font-semibold text-[#28243D]">
                          {repoName(item.repo_full_name)}
                        </span>
                        <span className="flex items-center gap-1 truncate text-[10px] text-[#77738D]">
                          <GitBranch className="h-3 w-3" />
                          {item.branch} · {item.file_count} files
                        </span>
                      </span>
                      {item.changed_count > 0 ? (
                        <span className="rounded-full bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-700">
                          {item.changed_count}
                        </span>
                      ) : null}
                    </button>
                  );
                })
              )}
            </div>
          </div>

          <div className="cod-side-section flex min-h-0 flex-1 flex-col">
            <div className="cod-section-head static cursor-default">
              <span className="flex items-center gap-2">
                <FileCode2 className="h-3.5 w-3.5 text-blue-600" />
                Workspace files
              </span>
              <span className="cod-count">{files.length}</span>
            </div>
            {activeWorkspace ? (
              <>
                <div className="relative mt-2">
                  <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#9b97b5]" />
                  <input
                    className="cod-input pl-8"
                    placeholder="Filter files…"
                    value={fileSearch}
                    onChange={(event) => setFileSearch(event.target.value)}
                    aria-label="Filter workspace files"
                  />
                </div>
                <div className="mt-2 min-h-0 flex-1 space-y-0.5 overflow-y-auto pr-1">
                  {visibleFiles.length === 0 ? (
                    <p className="px-1 py-2 text-[11px] text-[#77738D]">
                      {files.length === 0 ? "This workspace has no editable files." : "No files match the filter."}
                    </p>
                  ) : (
                    visibleFileGroups.map(({ folder, label, tag, isRepo, items }) => {
                      const collapsed = collapsedFolders.includes(folder);
                      const FolderIcon = isRepo ? FolderGit2 : collapsed ? Folder : FolderOpen;
                      return (
                        <div key={folder} className="mb-1">
                          <button
                            type="button"
                            onClick={() => toggleFolder(folder)}
                            title={isRepo ? `Repository files · ${label}` : folder}
                            aria-expanded={!collapsed}
                            className="flex w-full items-center gap-1.5 rounded-md px-1.5 py-1 text-left text-[10px] font-semibold uppercase tracking-wider text-[#77738D] transition hover:bg-[#FBF9FF]"
                          >
                            {collapsed ? (
                              <ChevronRight className="h-3 w-3 shrink-0" />
                            ) : (
                              <ChevronDown className="h-3 w-3 shrink-0" />
                            )}
                            <FolderIcon className="h-3.5 w-3.5 shrink-0 text-blue-600" />
                            <span className="truncate normal-case text-[#28243D]">{label}</span>
                            <span className="shrink-0 rounded-full bg-blue-50 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-blue-700">
                              {tag}
                            </span>
                            <span className="ml-auto shrink-0 text-[10px] font-normal text-[#9b97b5]">
                              {items.length}
                            </span>
                          </button>
                          {!collapsed ? (
                            <div className="mt-0.5 space-y-0.5 pl-2">{items.map(renderFileItem)}</div>
                          ) : null}
                        </div>
                      );
                    })
                  )}
                </div>
              </>
            ) : (
              <p className="px-1 py-2 text-[11px] leading-4 text-[#77738D]">
                Select a workspace above to browse its files.
              </p>
            )}
          </div>
        </aside>

        <main className="cod-centre">
          {!activeWorkspace ? (
            <div className="cod-empty-state">
              <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F0EDFF] text-blue-600">
                <Code2 className="h-6 w-6" />
              </span>
              <h2 className="text-lg font-semibold tracking-tight text-[#28243D]">
                Import a repository to start coding
              </h2>
              <p className="max-w-md text-center text-xs leading-5 text-[#77738D]">
                Coding Agent keeps an isolated local copy of the files you import. Every change is proposed as a diff,
                validated, and only applied after you approve it.
              </p>
              <div className="grid w-full max-w-xl gap-2 sm:grid-cols-2">
                {[
                  { icon: KeyRound, title: "1. Connect GitHub", detail: "Save a token securely; it is encrypted at rest." },
                  { icon: FolderGit2, title: "2. Import repository", detail: "Pull code and text files from a branch." },
                  { icon: Pencil, title: "3. Propose an edit", detail: "Use an AI instruction or edit the file manually." },
                  { icon: UploadCloud, title: "4. Approve & export", detail: "Push to a feature branch and open a pull request." },
                ].map(({ icon: Icon, title, detail }) => (
                  <div key={title} className="rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] p-3 text-left">
                    <div className="flex items-center gap-2 text-[12px] font-semibold text-[#28243D]">
                      <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[#F0EDFF] text-blue-600">
                        <Icon className="h-3.5 w-3.5" />
                      </span>
                      {title}
                    </div>
                    <p className="mt-1 text-[11px] leading-4 text-[#77738D]">{detail}</p>
                  </div>
                ))}
              </div>
              {!tokenReady ? (
                <p className="text-[11px] text-amber-700">Start by adding a GitHub token in the left sidebar.</p>
              ) : (
                <p className="text-[11px] text-[#77738D]">Choose a repository in the left sidebar and click Import repository.</p>
              )}
            </div>
          ) : !activeFile ? (
            <div className="cod-empty-state">
              <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F0EDFF] text-blue-600">
                <FileCode2 className="h-6 w-6" />
              </span>
              <h2 className="text-base font-semibold tracking-tight text-[#28243D]">
                {activeWorkspace.repo_full_name}
              </h2>
              <p className="text-xs text-[#77738D]">
                Branch <code className="rounded bg-[#F0EDFF] px-1.5 py-0.5 text-[#5b4bc4]">{activeWorkspace.branch}</code>{" "}
                at <code className="rounded bg-[#F0EDFF] px-1.5 py-0.5 text-[#5b4bc4]">{activeWorkspace.commit_sha.slice(0, 10)}</code>
              </p>
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] px-4 py-3">
                  <p className="text-lg font-semibold text-[#28243D]">{activeWorkspace.file_count}</p>
                  <p className="text-[10px] uppercase tracking-wider text-[#77738D]">Files</p>
                </div>
                <div className="rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] px-4 py-3">
                  <p className="text-lg font-semibold text-[#28243D]">{activeWorkspace.changed_count}</p>
                  <p className="text-[10px] uppercase tracking-wider text-[#77738D]">Local changes</p>
                </div>
                <div className="rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] px-4 py-3">
                  <p className="text-lg font-semibold text-[#28243D]">{files.length}</p>
                  <p className="text-[10px] uppercase tracking-wider text-[#77738D]">Editable</p>
                </div>
              </div>
              <p className="text-xs text-[#77738D]">
                No files were imported from this branch. Check the branch or repository and import again.
              </p>
            </div>
          ) : (
            <div className="flex min-h-0 flex-1 flex-col">
              <div className="flex flex-none flex-wrap items-center justify-between gap-3 border-b border-[#E5E0F5] bg-[#FBF9FF]/70 px-5 py-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <FileCode2 className="h-4 w-4 shrink-0 text-blue-600" />
                    <h2 className="truncate text-sm font-semibold text-[#28243D]">{activeFile.path}</h2>
                    {activeFile.changed ? (
                      <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700">
                        Modified
                      </span>
                    ) : (
                      <span className="rounded-full border border-[#E5E0F5] bg-[#F6F4FC] px-2 py-0.5 text-[10px] font-medium text-[#77738D]">
                        Original
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[10px] text-[#77738D]">
                    <span>{activeFile.language}</span>
                    <span>·</span>
                    <span>{activeFile.line_count} lines</span>
                    <span>·</span>
                    <span>{formatBytes(activeFile.size_bytes)}</span>
                    <span>·</span>
                    <span>{activeFile.encoding.toUpperCase()} / {activeFile.newline}</span>
                  </p>
                </div>
                <div className="flex items-center gap-1 rounded-[10px] border border-[#E5E0F5] bg-[#F6F4FC] p-1">
                  <button
                    type="button"
                    onClick={() => setEditMode("ai")}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-medium transition",
                      editMode === "ai" ? "bg-[#FBF9FF] text-blue-600 shadow-sm" : "text-[#77738D] hover:text-[#28243D]",
                    )}
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    AI instruction
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditMode("manual")}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-medium transition",
                      editMode === "manual" ? "bg-[#FBF9FF] text-blue-600 shadow-sm" : "text-[#77738D] hover:text-[#28243D]",
                    )}
                  >
                    <Pencil className="h-3.5 w-3.5" />
                    Manual edit
                  </button>
                </div>
              </div>

              {editMode === "ai" ? (
                <div className="cod-scroll flex-1 px-5 py-4">
                  <section className="rounded-xl border border-[#E5E0F5] bg-[#FBF9FF] p-4 shadow-[0_8px_24px_rgba(16,24,40,0.04)]">
                    <label htmlFor="coding-agent-instruction" className="flex items-center gap-2 text-xs font-semibold text-[#28243D]">
                      <Sparkles className="h-3.5 w-3.5 text-blue-600" />
                      Describe the change
                    </label>
                    <textarea
                      id="coding-agent-instruction"
                      className="cod-input mt-2 min-h-[76px] resize-y"
                      placeholder="e.g. Add input validation and raise ValueError when a or b is None"
                      value={instruction}
                      onChange={(event) => setInstruction(event.target.value)}
                      disabled={working}
                    />
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <p className="text-[10px] leading-4 text-[#77738D]">
                        {connection?.demo_mode
                          ? "Demo mode: AI code edits need a live LLM provider. Use Manual edit to propose changes now."
                          : "The AI returns the complete file. Nothing is written until you approve the diff."}
                      </p>
                      <button
                        type="button"
                        className="cod-primary"
                        onClick={() => void proposeAiEdit()}
                        disabled={working || instruction.trim().length < 3}
                      >
                        {busy === "edit" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                        Propose edit
                      </button>
                    </div>
                  </section>
                  <section className="mt-4">
                    <div className="mb-2 flex items-center justify-between">
                      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#77738D]">Current workspace file</h3>
                      <button
                        type="button"
                        className="cod-ghost"
                        onClick={() => activeWorkspace && void openFile(activeFile.path)}
                        disabled={working}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Reload
                      </button>
                    </div>
                    <div className="overflow-hidden rounded-xl border border-[#E5E0F5] bg-[#FBF9FF]">
                      <CodeBlock content={activeFile.content} />
                    </div>
                  </section>
                </div>
              ) : (
                <div className="cod-scroll flex flex-1 flex-col px-5 py-4">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-xs font-semibold text-[#28243D]">Edit file content</h3>
                      <p className="text-[10px] text-[#77738D]">
                        The edited content becomes a proposal for review; the file changes only after approval.
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        className="cod-ghost"
                        onClick={() => setManualContent(activeFile.content)}
                        disabled={working || manualContent === activeFile.content}
                      >
                        Reset
                      </button>
                      <button
                        type="button"
                        className="cod-primary"
                        onClick={() => void proposeManualEdit()}
                        disabled={working || manualContent === activeFile.content}
                      >
                        {busy === "edit" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Pencil className="h-3.5 w-3.5" />}
                        Propose manual edit
                      </button>
                    </div>
                  </div>
                  <textarea
                    className="cod-editor flex-1"
                    value={manualContent}
                    onChange={(event) => setManualContent(event.target.value)}
                    spellCheck={false}
                    aria-label={`Edit ${activeFile.name}`}
                    disabled={working}
                  />
                </div>
              )}
            </div>
          )}
        </main>

        <aside className="cod-review">
          <div className="cod-review-scroll">
            <section>
              <div className="cod-section-head static cursor-default">
                <span className="flex items-center gap-2">
                  <ShieldCheck className="h-3.5 w-3.5 text-blue-600" />
                  Human-in-the-loop review
                </span>
              </div>
              <p className="mt-1.5 text-[10px] leading-4 text-[#77738D]">
                Proposed edits and GitHub exports stay pending until you explicitly approve them.
              </p>
            </section>

            {editProposal ? (
              <section className="cod-card">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="text-xs font-semibold text-[#28243D]">Edit proposal</h3>
                    <p className="truncate text-[10px] text-[#77738D]" title={editProposal.path}>
                      {editProposal.path}
                    </p>
                  </div>
                  <StatusBadge status={editProposal.status} />
                </div>
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px]">
                  <span className="rounded-full border border-[#E5E0F5] bg-[#F6F4FC] px-2 py-0.5 font-medium text-[#5b5675]">
                    {editProposal.source === "ai" ? "AI generated" : "Manual edit"}
                  </span>
                  <span className="text-teal-700">+{editProposal.added_lines}</span>
                  <span className="text-rose-600">-{editProposal.removed_lines}</span>
                  <span className="text-[#77738D]">{editProposal.changed_lines} changed</span>
                </div>
                {editProposal.instruction ? (
                  <p className="mt-2 rounded-lg bg-[#F6F4FC] px-2.5 py-2 text-[11px] leading-4 text-[#4b4763]">
                    <span className="font-semibold text-[#28243D]">Instruction: </span>
                    {editProposal.instruction}
                  </p>
                ) : null}
                {editProposal.explanation ? (
                  <p className="mt-1.5 text-[11px] leading-4 text-[#4b4763]">{editProposal.explanation}</p>
                ) : null}
                <div className="mt-3">
                  <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#77738D]">Diff</p>
                  <DiffBox diff={editProposal.diff} />
                </div>
                {editProposal.validation_results.length > 0 ? (
                  <div className="mt-3">
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#77738D]">Validation</p>
                    <ValidationList checks={editProposal.validation_results} />
                  </div>
                ) : null}
                {editProposal.status === "proposed" ? (
                  <div className="mt-3 flex gap-2">
                    <button
                      type="button"
                      className="cod-primary flex-1 justify-center"
                      onClick={() => void approveEdit()}
                      disabled={working}
                    >
                      {busy === "approve-edit" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                      Approve &amp; apply
                    </button>
                    <button
                      type="button"
                      className="cod-danger"
                      onClick={() => void rejectEdit()}
                      disabled={working}
                    >
                      {busy === "reject-edit" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <X className="h-3.5 w-3.5" />}
                      Reject
                    </button>
                  </div>
                ) : editProposal.status === "applied" ? (
                  <p className="mt-3 rounded-lg border border-teal-200 bg-teal-50 px-2.5 py-2 text-[11px] leading-4 text-teal-800">
                    Applied to the local workspace. Nothing has been pushed to GitHub yet.
                  </p>
                ) : (
                  <p className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-2 text-[11px] leading-4 text-rose-700">
                    Proposal rejected. The workspace file was not modified.
                  </p>
                )}
              </section>
            ) : null}

            {exportPreview ? (
              <section className="cod-card">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="text-xs font-semibold text-[#28243D]">Export preview</h3>
                    <p className="truncate text-[10px] text-[#77738D]">
                      {exportPreview.repo_full_name} · {exportPreview.base_branch} → {exportPreview.feature_branch}
                    </p>
                  </div>
                  {exportPreview.approval_id ? <StatusBadge status="proposed" kind="export" /> : null}
                </div>
                <p className="mt-2 text-[11px] leading-4 text-[#4b4763]">{exportPreview.message}</p>
                {exportPreview.changes.length > 0 ? (
                  <>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[10px] text-[#77738D]">
                      <span className="font-semibold text-[#28243D]">{exportPreview.changes.length} file(s)</span>
                      <span>·</span>
                      <span>PR: {exportPreview.create_pull_request ? "yes" : "no"}</span>
                    </div>
                    <p className="mt-1.5 rounded-lg bg-[#F6F4FC] px-2.5 py-2 text-[11px] leading-4 text-[#4b4763]">
                      <span className="font-semibold text-[#28243D]">Commit: </span>
                      {exportPreview.commit_message}
                    </p>
                    <div className="mt-2 space-y-2">
                      {exportPreview.changes.map((change) => (
                        <details key={change.path} className="rounded-lg border border-[#E5E0F5] bg-[#FBF9FF]" open>
                          <summary className="flex cursor-pointer items-center justify-between gap-2 px-2.5 py-1.5 text-[11px] font-medium text-[#28243D]">
                            <span className="truncate" title={change.path}>{change.path}</span>
                            <span className="flex shrink-0 items-center gap-1.5 text-[10px] font-normal">
                              <span className="rounded-full bg-[#F6F4FC] px-1.5 py-0.5 text-[#5b5675]">{changeLabel(change)}</span>
                              <span className="text-teal-700">+{change.added_lines}</span>
                              <span className="text-rose-600">-{change.removed_lines}</span>
                            </span>
                          </summary>
                          <div className="px-2.5 pb-2">
                            <DiffBox diff={change.diff} />
                            {change.truncated ? (
                              <p className="mt-1 text-[10px] text-amber-700">Diff truncated in preview; the full file will be pushed.</p>
                            ) : null}
                          </div>
                        </details>
                      ))}
                    </div>
                  </>
                ) : null}
                {exportPreview.approval_id ? (
                  <div className="mt-3 flex gap-2">
                    <button
                      type="button"
                      className="cod-primary flex-1 justify-center"
                      onClick={() => void approveExport()}
                      disabled={working}
                    >
                      {busy === "approve-export" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <UploadCloud className="h-3.5 w-3.5" />}
                      Approve &amp; push
                    </button>
                    <button
                      type="button"
                      className="cod-danger"
                      onClick={() => void rejectExport()}
                      disabled={working}
                    >
                      {busy === "reject-export" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <X className="h-3.5 w-3.5" />}
                      Reject
                    </button>
                  </div>
                ) : null}
              </section>
            ) : null}

            {exportResult ? (
              <section className="cod-card border-teal-200 bg-teal-50/60">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold text-teal-800">
                    <CheckCircle2 className="h-4 w-4" />
                    Export complete
                  </h3>
                  <StatusBadge status="applied" kind="export" />
                </div>
                <p className="mt-2 text-[11px] leading-4 text-teal-900">{exportResult.message}</p>
                <p className="mt-1.5 text-[10px] text-teal-800">
                  {exportResult.repo_full_name} · {exportResult.base_branch} → {exportResult.feature_branch}
                </p>
                {exportResult.files.length > 0 ? (
                  <ul className="mt-2 space-y-0.5 text-[11px] text-teal-900">
                    {exportResult.files.map((path) => (
                      <li key={path} className="truncate">• {path}</li>
                    ))}
                  </ul>
                ) : null}
                <div className="mt-2 flex flex-wrap gap-2 text-[11px]">
                  {exportResult.commit_url ? (
                    <a className="cod-link" href={exportResult.commit_url} target="_blank" rel="noreferrer">
                      View commit <ExternalLink className="h-3 w-3" />
                    </a>
                  ) : null}
                  {exportResult.pr_url ? (
                    <a className="cod-link" href={exportResult.pr_url} target="_blank" rel="noreferrer">
                      Pull request #{exportResult.pr_number ?? ""} <ExternalLink className="h-3 w-3" />
                    </a>
                  ) : null}
                </div>
                {exportResult.pr_error ? (
                  <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-2 text-[11px] leading-4 text-amber-800">
                    {exportResult.pr_error}
                  </p>
                ) : null}
              </section>
            ) : null}

            {!editProposal && !exportPreview && !exportResult ? (
              <section className="rounded-xl border border-dashed border-[#d8ceff] bg-[#FBF9FF]/60 px-3 py-4 text-center">
                <ShieldCheck className="mx-auto h-5 w-5 text-[#b3a6ea]" />
                <p className="mt-1.5 text-[11px] font-medium text-[#4b4763]">No pending approvals</p>
                <p className="mt-0.5 text-[10px] leading-4 text-[#77738D]">
                  Propose an edit or preview an export to review it here.
                </p>
              </section>
            ) : null}

            {activeWorkspace ? (
              <section className="cod-card">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#28243D]">
                  <UploadCloud className="h-3.5 w-3.5 text-blue-600" />
                  Export to GitHub
                </h3>
                <p className="mt-1 text-[10px] leading-4 text-[#77738D]">
                  {activeWorkspace.changed_count > 0
                    ? `${activeWorkspace.changed_count} locally modified file(s) ready to export.`
                    : "No local changes yet. Approved edits appear here."}
                </p>
                <label className="mt-2 block text-[10px] font-medium text-[#5b5675]" htmlFor="coding-agent-commit">
                  Commit message
                </label>
                <input
                  id="coding-agent-commit"
                  className="cod-input mt-1"
                  placeholder="Describe the change for GitHub"
                  value={commitMessage}
                  onChange={(event) => setCommitMessage(event.target.value)}
                  disabled={working}
                />
                <label className="mt-2 block text-[10px] font-medium text-[#5b5675]" htmlFor="coding-agent-branch">
                  Feature branch
                </label>
                <input
                  id="coding-agent-branch"
                  className="cod-input mt-1"
                  value={exportBranch}
                  onChange={(event) => setExportBranch(event.target.value)}
                  disabled={working}
                />
                <label className="mt-2 flex items-center gap-2 text-[11px] text-[#4b4763]">
                  <input
                    type="checkbox"
                    className="h-3.5 w-3.5 accent-[#7357E8]"
                    checked={createPr}
                    onChange={(event) => setCreatePr(event.target.checked)}
                    disabled={working}
                  />
                  Open a pull request into <code className="rounded bg-[#F0EDFF] px-1 text-[#5b4bc4]">{activeWorkspace.branch}</code>
                </label>
                <button
                  type="button"
                  className="cod-primary mt-3 w-full justify-center"
                  onClick={() => void previewExport()}
                  disabled={working || !tokenReady}
                >
                  {busy === "export-preview" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <UploadCloud className="h-3.5 w-3.5" />}
                  Preview export
                </button>
                {!tokenReady ? (
                  <p className="mt-1.5 text-[10px] text-amber-700">Connect a GitHub token to export changes.</p>
                ) : (
                  <p className="mt-1.5 text-[10px] leading-4 text-[#77738D]">
                    Pushing to a feature branch never modifies <code>{activeWorkspace.branch}</code> directly.
                  </p>
                )}
                {activeWorkspace.last_export ? (
                  <p className="mt-2 border-t border-[#E5E0F5] pt-2 text-[10px] leading-4 text-[#77738D]">
                    Last export: {activeWorkspace.last_export.feature_branch} · {formatRelative(activeWorkspace.last_export.exported_at)}
                    {activeWorkspace.last_export.pr_url ? (
                      <a className="cod-link ml-1.5" href={activeWorkspace.last_export.pr_url} target="_blank" rel="noreferrer">
                        PR <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : null}
                  </p>
                ) : null}
              </section>
            ) : null}

            <section className="cod-card">
              <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#28243D]">
                <History className="h-3.5 w-3.5 text-blue-600" />
                Recent activity
              </h3>
              {history.length === 0 ? (
                <p className="mt-2 text-[11px] text-[#77738D]">No Coding Agent activity yet.</p>
              ) : (
                <ul className="mt-2 space-y-2">
                  {history.slice(0, 10).map((item) => {
                    const succeeded = item.status === "success";
                    const rejected = item.status === "rejected";
                    return (
                      <li key={item.id} className="flex items-start gap-2 text-[11px]">
                        <span
                          className={cn(
                            "mt-1 h-1.5 w-1.5 shrink-0 rounded-full",
                            rejected ? "bg-rose-400" : succeeded ? "bg-teal-500" : "bg-amber-400",
                          )}
                        />
                        <span className="min-w-0 flex-1">
                          <span className="flex items-center justify-between gap-2">
                            <strong className="truncate font-semibold text-[#28243D]">
                              {OPERATION_LABELS[item.operation] ?? item.operation}
                            </strong>
                            <span className="shrink-0 text-[10px] text-[#9b97b5]">{formatRelative(item.created_at)}</span>
                          </span>
                          {item.path ? (
                            <span className="block truncate text-[10px] text-[#5b5675]" title={item.path}>{item.path}</span>
                          ) : null}
                          {item.detail ? (
                            <span className="block truncate text-[10px] text-[#77738D]" title={item.detail}>{item.detail}</span>
                          ) : null}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          </div>
        </aside>
      </div>

      {error ? (
        <div className="cod-error" role="alert">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span className="min-w-0 flex-1">{error}</span>
          <button type="button" onClick={() => setError(null)} aria-label="Dismiss error">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ) : null}
    </div>
  );
}
