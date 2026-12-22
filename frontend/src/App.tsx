import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, FlaskConical, Loader2, RefreshCw, WifiOff, X } from "lucide-react";
import type {
  AttachmentDestination,
  ChatAttachmentInfo,
  ChatAttachmentOptions,
  ChatMessage,
  ConversationSummary,
  HealthResponse,
  TaskMode,
  ToolInfo,
  UserInfo,
} from "./types";
import { api, getErrorMessage, setActiveUserEmail } from "./lib/api";
import {
  CODE_FILE_EXTENSIONS,
  DOCUMENT_FILE_EXTENSIONS,
  LOADING_LABELS,
  TASK_MODES,
  WORKSPACES,
} from "./lib/constants";
import { docxFilename, downloadBlob } from "./lib/utils";
import {
  clearSession,
  loadSession,
  loadSidebarCollapsed,
  loadWorkspace,
  saveSession,
  saveSidebarCollapsed,
  saveWorkspace,
  type StoredSession,
} from "./lib/storage";
import LoginPage from "./components/LoginPage";
import Sidebar from "./components/Sidebar";
import ChatHeader from "./components/ChatHeader";
import WelcomeScreen from "./components/WelcomeScreen";
import MessageList from "./components/MessageList";
import ChatComposer from "./components/ChatComposer";
import KnowledgePanel from "./components/KnowledgePanel";
import GitHubCodePanel from "./components/GitHubCodePanel";
import FileConverterScreen from "./components/FileConverterScreen";
import IncidentManagement from "./components/incidents/IncidentManagement";
import SQLAssistantWorkspace from "./components/sql-assistant/SQLAssistantWorkspace";
import CodingAgentWorkspace from "./components/coding-agent/CodingAgentWorkspace";
import SettingsModal from "./components/SettingsModal";
import Modal from "./components/Modal";
import Toast, { type ToastKind, type ToastState } from "./components/Toast";

const LANGUAGE_MAP: Record<string, string> = {
  cs: "csharp",
  py: "python",
  js: "javascript",
  jsx: "jsx",
  ts: "typescript",
  tsx: "tsx",
  sql: "sql",
  json: "json",
  md: "markdown",
  txt: "text",
};

function isTaskMode(value: string): value is TaskMode {
  return TASK_MODES.some((mode) => mode.id === value);
}

function localUserFor(email: string, displayName?: string): UserInfo {
  const normalizedEmail = email.trim().toLowerCase();
  const fallbackName = normalizedEmail.split("@")[0] || "techpilot user";
  const formattedName = fallbackName
    .replace(/[._-]+/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
  return {
    id: `local:${normalizedEmail}`,
    email: normalizedEmail,
    display_name: displayName?.trim() || formattedName,
    role: "member",
  };
}

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [tools, setTools] = useState<ToolInfo[]>([]);
  const [session, setSession] = useState<StoredSession | null>(() => loadSession());
  const [currentUser, setCurrentUser] = useState<UserInfo | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationsLoading, setConversationsLoading] = useState(true);
  const [conversationsError, setConversationsError] = useState<string | null>(null);
  const [conversationsVersion, setConversationsVersion] = useState(0);
  const [conversationLoading, setConversationLoading] = useState(false);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [mode, setMode] = useState<TaskMode>("auto");
  const [workspace, setWorkspace] = useState(() => loadWorkspace(WORKSPACES[0]));
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [input, setInput] = useState("");
  const [draftVersion, setDraftVersion] = useState(0);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reportLoading, setReportLoading] = useState(false);
  const [attachmentOptions, setAttachmentOptions] = useState<ChatAttachmentOptions | null>(null);
  const [attachments, setAttachments] = useState<ChatAttachmentInfo[]>([]);
  const [pendingAttachmentFile, setPendingAttachmentFile] = useState<File | null>(null);
  const [attachmentUploading, setAttachmentUploading] = useState(false);
  const [attachmentError, setAttachmentError] = useState<string | null>(null);

  const [sidebarCollapsed, setSidebarCollapsed] = useState(loadSidebarCollapsed);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [knowledgeOpen, setKnowledgeOpen] = useState(false);
  const [githubCodeOpen, setGithubCodeOpen] = useState(false);
  const [githubInitialProposalId, setGithubInitialProposalId] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [docCount, setDocCount] = useState<number | null>(null);
  const [incidentMode, setIncidentMode] = useState(false);
  const [sqlMode, setSqlMode] = useState(false);
  const [codingMode, setCodingMode] = useState(false);
  const [demoBannerDismissed, setDemoBannerDismissed] = useState(false);

  const [toast, setToast] = useState<ToastState | null>(null);
  const [renameTarget, setRenameTarget] = useState<ConversationSummary | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<ConversationSummary | null>(null);
  const [dialogBusy, setDialogBusy] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const loadSeqRef = useRef(0);

  const notify = useCallback((kind: ToastKind, message: string) => {
    setToast({ id: Date.now(), kind, message });
  }, []);

  const refreshHealth = useCallback(async () => {
    try {
      const response = await api.health();
      setHealth(response);
      setHealthError(null);
    } catch (healthLoadError) {
      setHealth(null);
      setHealthError(getErrorMessage(healthLoadError));
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
    const timer = window.setInterval(() => void refreshHealth(), healthError ? 10_000 : 60_000);
    const onReconnect = () => void refreshHealth();
    window.addEventListener("focus", onReconnect);
    window.addEventListener("online", onReconnect);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", onReconnect);
      window.removeEventListener("online", onReconnect);
    };
  }, [refreshHealth, healthError]);

  useEffect(() => {
    if (!session) return;
    let cancelled = false;
    if (session.backendIdentity) {
      setActiveUserEmail(session.email);
    } else {
      setActiveUserEmail(null);
    }
    api
      .me()
      .then((response) => {
        if (cancelled) return;
        setCurrentUser(
          session.backendIdentity ? response : localUserFor(session.email, session.displayName),
        );
      })
      .catch(() => {
        if (!cancelled) setCurrentUser(localUserFor(session.email, session.displayName));
      });
    api
      .tools()
      .then((response) => {
        if (!cancelled) setTools(response.items);
      })
      .catch(() => {
        if (!cancelled) setTools([]);
      });
    api
      .documents()
      .then((response) => {
        if (!cancelled) setDocCount(response.total);
      })
      .catch(() => {
        if (!cancelled) setDocCount(null);
      });
    return () => {
      cancelled = true;
    };
  }, [session]);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(search), 250);
    return () => window.clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    if (!session) return;
    let cancelled = false;
    setConversationsLoading(true);
    setConversationsError(null);
    api
      .conversations({ search: debouncedSearch, workspace })
      .then((response) => {
        if (!cancelled) setConversations(response.items);
      })
      .catch((listError) => {
        if (!cancelled) setConversationsError(getErrorMessage(listError));
      })
      .finally(() => {
        if (!cancelled) setConversationsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [debouncedSearch, workspace, conversationsVersion, session]);

  useEffect(() => {
    if (!session) return;
    let cancelled = false;
    api
      .chatAttachmentOptions({ workspace, conversationId: selectedId })
      .then((response) => {
        if (!cancelled) setAttachmentOptions(response);
      })
      .catch(() => {
        if (!cancelled) setAttachmentOptions(null);
      });
    return () => {
      cancelled = true;
    };
  }, [workspace, selectedId, conversationsVersion, session]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 5200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    if (!health?.demo_mode) setDemoBannerDismissed(false);
  }, [health?.demo_mode]);

  const bumpFocus = () => setDraftVersion((value) => value + 1);

  const resetConversationState = () => {
    loadSeqRef.current += 1;
    setSelectedId(null);
    setMessages([]);
    setMode("auto");
    setInput("");
    setError(null);
    setConversationLoading(false);
    setAttachments([]);
    setPendingAttachmentFile(null);
    setAttachmentError(null);
  };

  const handleNewChat = () => {
    if (sending) {
      notify("info", "Stop the current response before starting a new chat.");
      return;
    }
    setIncidentMode(false);
    setSqlMode(false);
    setCodingMode(false);
    resetConversationState();
    setSearch("");
    setMobileSidebarOpen(false);
  };

  const handleHome = () => {
    if (sending) {
      notify("info", "Stop the current response before returning home.");
      return;
    }
    setIncidentMode(false);
    setSqlMode(false);
    setCodingMode(false);
    setKnowledgeOpen(false);
    setGithubCodeOpen(false);
    resetConversationState();
    setSearch("");
    setMobileSidebarOpen(false);
  };

  const openConversation = async (id: string) => {
    if (sending) {
      notify("info", "Stop the current response before switching conversations.");
      return;
    }
    setMobileSidebarOpen(false);
    setSelectedId(id);
    setError(null);
    setConversationLoading(true);
    const sequence = ++loadSeqRef.current;
    try {
      const detail = await api.conversation(id);
      if (sequence !== loadSeqRef.current) return;
      setMessages(detail.messages);
      if (isTaskMode(detail.task_mode)) setMode(detail.task_mode);
      setPendingAttachmentFile(null);
      setAttachmentError(null);
      const conversationAttachments = await api
        .conversationAttachments(id)
        .catch(() => null);
      if (sequence !== loadSeqRef.current) return;
      setAttachments(conversationAttachments?.items ?? []);
    } catch (loadError) {
      if (sequence !== loadSeqRef.current) return;
      const message = getErrorMessage(loadError);
      setError(message);
      setMessages([]);
      notify("error", message);
    } finally {
      if (sequence === loadSeqRef.current) setConversationLoading(false);
    }
  };

  const handleWorkspaceChange = (nextWorkspace: string) => {
    if (sending) {
      notify("info", "Stop the current response before switching workspaces.");
      return;
    }
    setWorkspace(nextWorkspace);
    saveWorkspace(nextWorkspace);
    setSearch("");
    resetConversationState();
    setMobileSidebarOpen(false);
  };

  const handleModeChange = (nextMode: TaskMode) => {
    setMode(nextMode);
    setError(null);
  };

  const handleSidebarToggle = () => {
    setSidebarCollapsed((previous) => {
      const next = !previous;
      saveSidebarCollapsed(next);
      return next;
    });
  };

  const handleSend = async () => {
    const text = input.trim();
    if (!text || sending) return;

    setSending(true);
    setError(null);
    setInput("");
    const outgoingAttachments = attachments.filter(
      (attachment) => attachment.status === "ready" || attachment.status === "indexed",
    );
    const optimisticId = `pending-${Date.now()}`;
    const optimistic: ChatMessage = {
      id: optimisticId,
      role: "user",
      content: text,
      task_mode: mode,
      metadata: outgoingAttachments.length
        ? {
            attachments: outgoingAttachments.map((attachment) => ({
              id: attachment.id,
              filename: attachment.filename,
              file_type: attachment.file_type,
              destination: attachment.destination,
            })),
          }
        : {},
      created_at: new Date().toISOString(),
      pending: true,
    };
    setMessages((previous) => [...previous, optimistic]);

    const controller = new AbortController();
    abortRef.current = controller;
    const conversationId = selectedId;

    try {
      const response = await api.chat(
        {
          message: text,
          conversation_id: conversationId,
          task_mode: mode,
          workspace,
          attachment_ids: outgoingAttachments.map((attachment) => attachment.id),
        },
        controller.signal,
      );
      setMessages((previous) =>
        previous.map((message) =>
          message.id === optimisticId ? { ...message, pending: false } : message,
        ).concat(response.message),
      );
      setSelectedId(response.conversation_id);
      const storedAttachments = await api
        .conversationAttachments(response.conversation_id)
        .catch(() => null);
      setAttachments(storedAttachments?.items ?? []);
      setConversationsVersion((version) => version + 1);
    } catch (sendError) {
      const aborted =
        sendError instanceof DOMException && sendError.name === "AbortError";
      if (aborted) {
        setMessages((previous) =>
          previous.map((message) =>
            message.id === optimisticId
              ? { ...message, pending: false, metadata: { ...message.metadata, error: "stopped" } }
              : message,
          ),
        );
        notify("info", "Stopped waiting. The server may still finish the response in the background.");
        setConversationsVersion((version) => version + 1);
      } else {
        const message = getErrorMessage(sendError);
        setError(message);
        setMessages((previous) =>
          previous.map((item) =>
            item.id === optimisticId
              ? { ...item, pending: false, metadata: { ...item.metadata, error: message } }
              : item,
          ),
        );
        notify("error", message);
        if (conversationId) setConversationsVersion((version) => version + 1);
      }
    } finally {
      setSending(false);
      abortRef.current = null;
    }
  };

  const handleStop = () => {
    abortRef.current?.abort();
  };

  const handleFollowup = (prompt: string) => {
    setInput(prompt);
    bumpFocus();
  };

  const handleAttachCodeFile = async (file: File) => {
    const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
    if (!CODE_FILE_EXTENSIONS.includes(`.${extension}`)) {
      notify("error", "Unsupported code file type. Use the Code button for programming files, or open the GitHub Code workspace to browse repository files.");
      return;
    }
    if (file.size > 1_500_000) {
      notify("error", "That file is too large to attach. Keep code attachments under 1.5 MB.");
      return;
    }
    try {
      const content = await file.text();
      const language = LANGUAGE_MAP[extension] ?? extension;
      const block = `\`\`\`${language}\n${content.trimEnd()}\n\`\`\``;
      setInput((previous) => (previous.trim() ? `${previous.trim()}\n\n${block}` : block));
      bumpFocus();
      notify("success", `${file.name} added to the message as text.`);
    } catch {
      notify("error", "Could not read that file.");
    }
  };

  const handleAttachDocument = (file: File) => {
    const extension = file.name.includes(".")
      ? `.${file.name.split(".").pop()?.toLowerCase()}`
      : "";
    if (!DOCUMENT_FILE_EXTENSIONS.includes(extension) && !CODE_FILE_EXTENSIONS.includes(extension)) {
      notify("error", "Unsupported attachment type. Use TXT, MD, PDF, DOCX, XLSX, CSV, JSON, YAML or a supported programming file.");
      return;
    }
    const maxMb = attachmentOptions?.max_upload_mb ?? 20;
    if (file.size > maxMb * 1024 * 1024) {
      notify("error", `That file exceeds the ${maxMb} MB attachment limit.`);
      return;
    }
    setPendingAttachmentFile(file);
    setAttachmentError(null);
  };

  const handleConfirmAttachment = async (destination: AttachmentDestination) => {
    if (!pendingAttachmentFile || attachmentUploading) return;
    setAttachmentUploading(true);
    setAttachmentError(null);
    try {
      const result = await api.uploadChatAttachment({
        file: pendingAttachmentFile,
        destination,
        workspace,
        projectId: attachmentOptions?.project_id ?? null,
        conversationId: selectedId,
        confirm: destination !== "temporary",
      });
      setAttachments((previous) => [
        ...previous.filter((attachment) => attachment.id !== result.id),
        result,
      ]);
      setPendingAttachmentFile(null);
      if (result.status === "failed") {
        notify("error", result.message || result.error_message || "The attachment could not be processed.");
      } else if (result.github_error) {
        notify("info", result.message);
      } else if (result.duplicate) {
        notify("info", result.message);
      } else {
        notify("success", result.message);
      }
      if (destination !== "temporary") {
        api
          .documents()
          .then((response) => setDocCount(response.total))
          .catch(() => undefined);
        setConversationsVersion((version) => version + 1);
      }
    } catch (uploadError) {
      const message = getErrorMessage(uploadError);
      setAttachmentError(message);
      notify("error", message);
    } finally {
      setAttachmentUploading(false);
    }
  };

  const handleCancelAttachment = () => {
    if (attachmentUploading) return;
    setPendingAttachmentFile(null);
    setAttachmentError(null);
  };

  const handleRemoveAttachment = (attachmentId: string) => {
    const target = attachments.find((attachment) => attachment.id === attachmentId);
    setAttachments((previous) => previous.filter((attachment) => attachment.id !== attachmentId));
    if (!target) return;
    api
      .deleteChatAttachment(attachmentId)
      .catch((removeError) => {
        notify("error", getErrorMessage(removeError));
        setAttachments((previous) =>
          previous.some((attachment) => attachment.id === target.id)
            ? previous
            : [...previous, target],
        );
      });
  };

  const handleGenerateReport = async () => {
    if (!selectedId || reportLoading) return;
    setReportLoading(true);
    setError(null);
    try {
      const report = await api.generateReport(selectedId);
      const blob = await api.exportDocx({
        markdown: report.markdown,
        title: report.title,
        filename: report.filename,
      });
      const filename = docxFilename(report.filename);
      downloadBlob(filename, blob);
      const detail = await api.conversation(selectedId);
      setMessages(detail.messages);
      setConversationsVersion((version) => version + 1);
      notify("success", `Report downloaded as ${filename}.`);
    } catch (reportError) {
      const message = getErrorMessage(reportError);
      setError(message);
      notify("error", message);
    } finally {
      setReportLoading(false);
    }
  };

  const openRename = (conversation: ConversationSummary) => {
    setRenameTarget(conversation);
    setRenameValue(conversation.title);
  };

  const submitRename = async () => {
    const title = renameValue.trim();
    if (!renameTarget || !title || dialogBusy) return;
    setDialogBusy(true);
    try {
      await api.renameConversation(renameTarget.id, title);
      setConversationsVersion((version) => version + 1);
      setRenameTarget(null);
      notify("success", "Conversation renamed.");
    } catch (renameError) {
      notify("error", getErrorMessage(renameError));
    } finally {
      setDialogBusy(false);
    }
  };

  const openDelete = (conversation: ConversationSummary) => {
    if (sending && conversation.id === selectedId) {
      notify("info", "Stop the current response before deleting this conversation.");
      return;
    }
    setDeleteTarget(conversation);
  };

  const submitDelete = async () => {
    if (!deleteTarget || dialogBusy) return;
    setDialogBusy(true);
    try {
      await api.deleteConversation(deleteTarget.id);
      if (deleteTarget.id === selectedId) resetConversationState();
      setDeleteTarget(null);
      setConversationsVersion((version) => version + 1);
      notify("success", "Conversation deleted.");
    } catch (deleteError) {
      notify("error", getErrorMessage(deleteError));
    } finally {
      setDialogBusy(false);
    }
  };

  const handleSignIn = async (email: string, password: string) => {
    void password;
    const normalized = email.trim().toLowerCase();
    let user: UserInfo;
    let backendIdentity = false;
    setActiveUserEmail(normalized);
    try {
      user = await api.me(AbortSignal.timeout(4_000));
      backendIdentity = true;
    } catch {
      setActiveUserEmail(null);
      user = localUserFor(normalized);
    }
    const nextSession: StoredSession = {
      email: user.email,
      displayName: user.display_name,
      role: user.role,
      backendIdentity,
    };
    saveSession(nextSession);
    setSession(nextSession);
    setCurrentUser(user);
    setConversationsVersion((version) => version + 1);
  };

  const handleCreateAccount = async (name: string, email: string, password: string) => {
    void password;
    const normalized = email.trim().toLowerCase();
    setActiveUserEmail(null);
    const user = localUserFor(normalized, name);
    const nextSession: StoredSession = {
      email: user.email,
      displayName: user.display_name,
      role: user.role,
      backendIdentity: false,
    };
    saveSession(nextSession);
    setSession(nextSession);
    setCurrentUser(user);
    setConversationsVersion((version) => version + 1);
  };

  const handleForgotPassword = async (email: string) => {
    void email;
    await Promise.resolve();
  };

  const handleSignOut = () => {
    setActiveUserEmail(null);
    clearSession();
    setSession(null);
    setCurrentUser(null);
    setIncidentMode(false);
    setSqlMode(false);
    setCodingMode(false);
    setKnowledgeOpen(false);
    setGithubCodeOpen(false);
    setSettingsOpen(false);
    setMobileSidebarOpen(false);
    resetConversationState();
    setConversationsVersion((version) => version + 1);
  };

  if (!session) {
    return (
      <LoginPage
        onSignIn={handleSignIn}
        onCreateAccount={handleCreateAccount}
        onForgotPassword={handleForgotPassword}
      />
    );
  }

  const selectedConversation =
    conversations.find((conversation) => conversation.id === selectedId) ?? null;
  const canGenerateReport =
    Boolean(selectedId) &&
    mode !== "converter" &&
    messages.some((message) => message.role === "assistant" && !message.pending);
  const loadingLabel = LOADING_LABELS[mode];

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[#F6F3FF] text-slate-900">
      <Sidebar
        conversations={conversations}
        conversationsLoading={conversationsLoading}
        conversationsError={conversationsError}
        selectedId={selectedId}
        search={search}
        onSearchChange={setSearch}
        onSelectConversation={(id) => void openConversation(id)}
        onNewChat={handleNewChat}
        mode={mode}
        onModeChange={handleModeChange}
        workspace={workspace}
        onWorkspaceChange={handleWorkspaceChange}
        collapsed={sidebarCollapsed}
        onToggleCollapse={handleSidebarToggle}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
        onRenameConversation={openRename}
        onDeleteConversation={openDelete}
        onOpenSettings={() => setSettingsOpen(true)}
        onOpenKnowledge={() => setKnowledgeOpen(true)}
         incidentOpen={incidentMode}
        onOpenIncidents={() => {
          setIncidentMode(true);
          setSqlMode(false);
          setCodingMode(false);
          setMobileSidebarOpen(false);
         }}
         sqlOpen={sqlMode}
        onOpenSql={() => {
          setSqlMode(true);
          setIncidentMode(false);
          setCodingMode(false);
          setMobileSidebarOpen(false);
        }}
        codingOpen={codingMode}
        onOpenCoding={() => {
          setCodingMode(true);
          setSqlMode(false);
          setIncidentMode(false);
          setMobileSidebarOpen(false);
        }}
        demoMode={health?.demo_mode ?? true}
        user={currentUser}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        {incidentMode ? (
          <IncidentManagement
            user={currentUser}
            onExit={() => setIncidentMode(false)}
            onNotify={notify}
          />
        ) : sqlMode ? (
          <SQLAssistantWorkspace onExit={() => setSqlMode(false)} onNotify={notify} />
        ) : codingMode ? (
          <CodingAgentWorkspace onExit={() => setCodingMode(false)} onNotify={notify} />
        ) : (
          <>
        <ChatHeader
          health={health}
          healthError={healthError}
          mode={mode}
          conversation={selectedConversation}
          docCount={docCount}
          onOpenSidebar={() => setMobileSidebarOpen(true)}
          onOpenKnowledge={() => setKnowledgeOpen(true)}
          onOpenGitHubCode={() => {
            setGithubInitialProposalId(null);
            setGithubCodeOpen(true);
          }}
          onOpenSettings={() => setSettingsOpen(true)}
          onHome={handleHome}
          onSignOut={handleSignOut}
          onGenerateReport={() => void handleGenerateReport()}
          reportLoading={reportLoading}
          canGenerateReport={canGenerateReport}
        />

        {healthError && (
          <div className="flex items-center gap-2 border-b border-rose-200 bg-rose-50 px-4 py-2 text-[11px] text-rose-700">
            <WifiOff className="h-3.5 w-3.5 shrink-0" />
            <span className="min-w-0 flex-1 truncate">
              Backend unavailable at the configured API endpoint. ({healthError})
            </span>
            <button
              type="button"
              onClick={() => void refreshHealth()}
              className="inline-flex shrink-0 items-center gap-1 rounded-md border border-rose-200 px-2 py-1 font-medium hover:bg-rose-100"
            >
              <RefreshCw className="h-3 w-3" />
              Retry
            </button>
          </div>
        )}

        {health?.demo_mode && !demoBannerDismissed && (
          <div className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-[11px] text-amber-800">
            <FlaskConical className="h-3.5 w-3.5 shrink-0 text-amber-500" />
            <span className="min-w-0 flex-1">
              <strong className="font-semibold text-amber-900">Demo mode:</strong> deterministic
              responses and hash-based retrieval. Add a Gemini key in Settings for live reasoning.
            </span>
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className="hidden shrink-0 rounded-md border border-amber-300 px-2 py-1 font-medium hover:bg-amber-100 sm:block"
            >
              Configure
            </button>
            <button
              type="button"
              onClick={() => setDemoBannerDismissed(true)}
              className="shrink-0 rounded-md p-1 hover:bg-amber-100"
              aria-label="Dismiss demo notice"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

          <main className="min-h-0 flex-1 overflow-y-auto bg-[#FAF8FF]">
          {mode === "converter" ? (
            <FileConverterScreen
              onNotify={notify}
              onBackToChat={() => {
                setMode("auto");
                setError(null);
              }}
            />
          ) : conversationLoading ? (
            <div className="flex h-full flex-col items-center justify-center gap-3 text-[#77738D]">
              <Loader2 className="h-5 w-5 animate-spin text-brand-500" />
              <p className="text-xs">Loading conversation…</p>
            </div>
          ) : messages.length === 0 ? (
            <WelcomeScreen userName={currentUser?.display_name} />
          ) : (
            <MessageList
              messages={messages}
              sending={sending}
              loadingLabel={loadingLabel}
              onFollowup={handleFollowup}
              onOpenGitHubProposal={(proposalId) => {
                setGithubInitialProposalId(proposalId);
                setGithubCodeOpen(true);
              }}
            />
          )}
        </main>

        {error && (
          <div className="mx-auto flex w-full max-w-4xl items-start gap-2 bg-[#FAF8FF] px-4 pt-2 sm:px-6">
            <div className="flex flex-1 items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span className="min-w-0 flex-1">{error}</span>
              <button
                type="button"
                onClick={() => setError(null)}
                className="shrink-0 rounded p-0.5 hover:bg-rose-100"
                aria-label="Dismiss error"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          </div>
        )}

        {mode !== "converter" && (
          <ChatComposer
            value={input}
            onChange={setInput}
            onSend={() => void handleSend()}
            onStop={handleStop}
            sending={sending}
            mode={mode}
            onModeChange={handleModeChange}
            onAttachCodeFile={(file) => void handleAttachCodeFile(file)}
            onAttachDocument={handleAttachDocument}
            onConfirmAttachment={(destination) => void handleConfirmAttachment(destination)}
            onCancelAttachment={handleCancelAttachment}
            onRemoveAttachment={handleRemoveAttachment}
            attachments={attachments}
            attachmentOptions={attachmentOptions}
            pendingAttachment={pendingAttachmentFile}
            attachmentUploading={attachmentUploading}
            attachmentError={attachmentError}
            onOpenKnowledge={() => setKnowledgeOpen(true)}
            onConfigureGitHub={() => {
              setGithubInitialProposalId(null);
              setGithubCodeOpen(true);
            }}
            draftVersion={draftVersion}
          />
        )}
          </>
        )}
      </div>

      <KnowledgePanel
        open={knowledgeOpen}
        onClose={() => setKnowledgeOpen(false)}
        onNotify={notify}
        onDocumentsChanged={setDocCount}
      />

      <GitHubCodePanel
        open={githubCodeOpen}
        onClose={() => {
          setGithubCodeOpen(false);
          setGithubInitialProposalId(null);
        }}
        projectId={attachmentOptions?.project_id ?? null}
        projectName={attachmentOptions?.project_name ?? null}
        initialProposalId={githubInitialProposalId}
        onNotify={notify}
        onGitHubConfigured={() => setConversationsVersion((value) => value + 1)}
      />

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        health={health}
        healthError={healthError}
        tools={tools}
        onRefreshHealth={() => void refreshHealth()}
        isAdmin={currentUser?.role === "admin"}
        initialProjectId={attachmentOptions?.project_id ?? null}
        onNotify={notify}
      />

      <Modal
        open={Boolean(renameTarget)}
        onClose={() => {
          if (!dialogBusy) setRenameTarget(null);
        }}
        title="Rename conversation"
        description="Give this conversation a clearer title."
        footer={
          <>
            <button
              type="button"
              className="ghost-button px-3 py-2 text-xs"
              onClick={() => setRenameTarget(null)}
              disabled={dialogBusy}
            >
              Cancel
            </button>
            <button
              type="button"
              className="primary-button px-4 py-2 text-xs"
              onClick={() => void submitRename()}
              disabled={!renameValue.trim() || dialogBusy}
            >
              {dialogBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Save
            </button>
          </>
        }
      >
        <label htmlFor="rename-title" className="mb-1.5 block text-xs font-medium text-[#77738D]">
          Conversation title
        </label>
        <input
          id="rename-title"
          value={renameValue}
          onChange={(event) => setRenameValue(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              void submitRename();
            }
          }}
          maxLength={120}
          className="field"
          autoFocus
        />
      </Modal>

      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => {
          if (!dialogBusy) setDeleteTarget(null);
        }}
        title="Delete conversation"
        description="This permanently removes the conversation and its messages from local storage."
        footer={
          <>
            <button
              type="button"
              className="ghost-button px-3 py-2 text-xs"
              onClick={() => setDeleteTarget(null)}
              disabled={dialogBusy}
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => void submitDelete()}
              disabled={dialogBusy}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-rose-500 px-4 py-2 text-xs font-semibold text-white transition hover:bg-rose-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {dialogBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Delete
            </button>
          </>
        }
      >
        <p className="text-sm text-[#4b4763]">
          Delete <strong className="text-[#28243D]">{deleteTarget?.title}</strong>?
        </p>
      </Modal>

      <Toast toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
