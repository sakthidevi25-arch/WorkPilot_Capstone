import type {
  AttachmentDestination,
  AuditListResponse,
  BatchIngestResponse,
  ChatAttachmentInfo,
  ChatAttachmentListResponse,
  ChatAttachmentOptions,
  ChatResponse,
  CodingAgentConnectionInfo,
  CodingAgentFileListResponse,
  CodingAgentFileResponse,
  CodingAgentHistoryResponse,
  CodingAgentPendingListResponse,
  CodingAgentResponse,
  CodingAgentWorkspaceInfo,
  CodingAgentWorkspaceListResponse,
  ConversionFormat,
  ConversionStatusResponse,
  ConverterCapabilities,
  ConvertResponse,
  ConversationDetail,
  ConversationListResponse,
  DocumentListResponse,
  GitHubBranchListResponse,
  GitHubCodeConnection,
  GitHubCodeDirectoryResponse,
  GitHubCodeFile,
  GitHubCodeProposal,
  GitHubCodeProposalListResponse,
  GitHubConfigInfo,
  GitHubRepositoryListResponse,
  GitHubSyncResponse,
  GitHubValidationRequest,
  GitHubValidationResponse,
  HealthResponse,
  IncidentAnalysis,
  IncidentConfig,
  IncidentCreatePayload,
  IncidentCreateResponse,
  IncidentDashboardResponse,
  IncidentListParams,
  IncidentListResponse,
  IncidentPreviewResponse,
  IncidentRecord,
  IncidentUploadResponse,
  SQLAssistantResponse,
  SQLDatabaseInfo,
  SQLExplorerResponse,
  SQLInspection,
  IngestResponse,
  ProjectInfo,
  ProjectListResponse,
  ReportResponse,
  TaskMode,
  ToolListResponse,
  UserInfo,
} from "../types";

const DEFAULT_API_BASE_URL = import.meta.env.PROD
  ? "https://workpilot-api-0q5g.onrender.com"
  : "http://127.0.0.1:8000";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL
).replace(/\/$/, "");

const API_REQUEST_TIMEOUT_MS = 60_000;

function requestSignal(signal?: AbortSignal | null): AbortSignal {
  return signal || AbortSignal.timeout(API_REQUEST_TIMEOUT_MS);
}

const ACTIVE_USER_KEY = "workpilot.activeUser";

export function getActiveUserEmail(): string | null {
  try {
    return window.localStorage.getItem(ACTIVE_USER_KEY);
  } catch {
    return null;
  }
}

export function setActiveUserEmail(email: string | null): void {
  try {
    if (email) window.localStorage.setItem(ACTIVE_USER_KEY, email);
    else window.localStorage.removeItem(ACTIVE_USER_KEY);
  } catch {
    // The in-memory UI still works if storage is unavailable.
  }
}

function authHeaders(headers: Headers): Headers {
  const email = getActiveUserEmail();
  if (email && !headers.has("X-WorkPilot-User")) {
    headers.set("X-WorkPilot-User", email);
  }
  return headers;
}

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(message: string, status: number, code = "request_failed", details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = authHeaders(new Headers(options.headers));
  const isFormData = options.body instanceof FormData;
  if (options.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      signal: requestSignal(options.signal),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(
      `Cannot reach the TechPilot backend at ${API_BASE_URL}. Check the backend URL and network connection.`,
      0,
      "network_error",
    );
  }

  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    let code = "request_failed";
    let details: unknown;
    try {
      const body = await response.json();
      if (body?.error) {
        message = body.error.message || message;
        code = body.error.code || code;
        details = body.error.details;
      } else if (body?.detail) {
        message = typeof body.detail === "string" ? body.detail : message;
      }
    } catch {
      // Non-JSON error body: keep the generic message.
    }
    throw new ApiError(message, response.status, code, details);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

async function requestBlob(path: string, options: RequestInit = {}): Promise<Blob> {
  const headers = authHeaders(new Headers(options.headers));
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      signal: requestSignal(options.signal),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(
      `Cannot reach the TechPilot backend at ${API_BASE_URL}. Check the backend URL and network connection.`,
      0,
      "network_error",
    );
  }

  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    let code = "request_failed";
    let details: unknown;
    try {
      const body = await response.json();
      if (body?.error) {
        message = body.error.message || message;
        code = body.error.code || code;
        details = body.error.details;
      } else if (body?.detail) {
        message = typeof body.detail === "string" ? body.detail : message;
      }
    } catch {
      // Non-JSON error body: keep the generic message.
    }
    throw new ApiError(message, response.status, code, details);
  }

  return await response.blob();
}

export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export const api = {
  health: () => request<HealthResponse>("/health"),

  tools: () => request<ToolListResponse>("/api/tools"),

  me: (signal?: AbortSignal) => request<UserInfo>("/api/users/me", { signal }),

  projects: () => request<ProjectListResponse>("/api/projects"),

  project: (projectId: string) =>
    request<ProjectInfo>(`/api/projects/${encodeURIComponent(projectId)}`),

  createProject: (payload: { name: string; description?: string; slug?: string | null }) =>
    request<ProjectInfo>("/api/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  conversations: (params: {
    search?: string;
    workspace?: string;
    projectId?: string | null;
  } = {}) => {
    const query = new URLSearchParams();
    if (params.search) query.set("search", params.search);
    if (params.workspace) query.set("workspace", params.workspace);
    if (params.projectId) query.set("project_id", params.projectId);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return request<ConversationListResponse>(`/api/conversations${suffix}`);
  },

  conversation: (id: string) =>
    request<ConversationDetail>(`/api/conversations/${encodeURIComponent(id)}`),

  renameConversation: (id: string, title: string) =>
    request<ConversationDetail>(`/api/conversations/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }),

  deleteConversation: (id: string) =>
    request<void>(`/api/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }),

  chat: (
    payload: {
      message: string;
      conversation_id?: string | null;
      task_mode: TaskMode;
      workspace: string;
      project_id?: string | null;
      attachment_ids?: string[];
    },
    signal?: AbortSignal,
  ) =>
    request<ChatResponse>("/api/chat", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    }),

  chatAttachmentOptions: (params: {
    workspace?: string;
    projectId?: string | null;
    conversationId?: string | null;
  } = {}) => {
    const query = new URLSearchParams();
    if (params.workspace) query.set("workspace", params.workspace);
    if (params.projectId) query.set("project_id", params.projectId);
    if (params.conversationId) query.set("conversation_id", params.conversationId);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return request<ChatAttachmentOptions>(`/api/chat/attachments/options${suffix}`);
  },

  uploadChatAttachment: (payload: {
    file: File;
    destination: AttachmentDestination;
    workspace: string;
    projectId?: string | null;
    conversationId?: string | null;
    confirm?: boolean;
  }) => {
    const form = new FormData();
    form.append("file", payload.file);
    form.append("destination", payload.destination);
    form.append("workspace", payload.workspace);
    if (payload.projectId) form.append("project_id", payload.projectId);
    if (payload.conversationId) form.append("conversation_id", payload.conversationId);
    if (payload.confirm) form.append("confirm", "true");
    return request<ChatAttachmentInfo>("/api/chat/attachments", {
      method: "POST",
      body: form,
    });
  },

  conversationAttachments: (conversationId: string) =>
    request<ChatAttachmentListResponse>(
      `/api/chat/attachments?conversation_id=${encodeURIComponent(conversationId)}`,
    ),

  deleteChatAttachment: (attachmentId: string) =>
    request<void>(`/api/chat/attachments/${encodeURIComponent(attachmentId)}`, {
      method: "DELETE",
    }),

  documents: () => request<DocumentListResponse>("/api/documents"),

  uploadDocument: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<IngestResponse>("/api/documents/upload", { method: "POST", body: form });
  },

  deleteDocument: (sourceId: string) =>
    request<void>(`/api/documents/${encodeURIComponent(sourceId)}`, { method: "DELETE" }),

  projectDocuments: (projectId: string) =>
    request<DocumentListResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/documents`,
    ),

  uploadProjectDocuments: (projectId: string, files: File[]) => {
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    return request<BatchIngestResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/documents`,
      { method: "POST", body: form },
    );
  },

  deleteProjectDocument: (projectId: string, documentId: string) =>
    request<void>(
      `/api/projects/${encodeURIComponent(projectId)}/documents/${encodeURIComponent(documentId)}`,
      { method: "DELETE" },
    ),

  reindexProjectDocument: (projectId: string, documentId: string) =>
    request<IngestResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/documents/${encodeURIComponent(documentId)}/reindex`,
      { method: "POST" },
    ),

  downloadProjectDocument: (projectId: string, documentId: string) =>
    requestBlob(
      `/api/projects/${encodeURIComponent(projectId)}/documents/${encodeURIComponent(documentId)}/download`,
    ),

  githubConfig: (projectId: string) =>
    request<GitHubConfigInfo>(
      `/api/projects/${encodeURIComponent(projectId)}/github`,
    ),

  saveGitHubConfig: (
    projectId: string,
    payload: {
      repo_full_name: string;
      branch: string;
      root_path?: string;
      token?: string | null;
      enabled: boolean;
      validate?: boolean;
    },
  ) =>
    request<GitHubConfigInfo>(
      `/api/projects/${encodeURIComponent(projectId)}/github`,
      { method: "PUT", body: JSON.stringify(payload) },
    ),

  validateGitHubConfig: (projectId: string, payload: GitHubValidationRequest) =>
    request<GitHubValidationResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/github/validate`,
      { method: "POST", body: JSON.stringify(payload) },
    ),

  removeGitHubConfig: (projectId: string) =>
    request<void>(`/api/projects/${encodeURIComponent(projectId)}/github`, {
      method: "DELETE",
    }),

  syncGitHub: (projectId: string) =>
    request<GitHubSyncResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/github/sync`,
      { method: "POST" },
    ),

  githubCodeConnection: (projectId: string) =>
    request<GitHubCodeConnection>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/connection`,
    ),

  githubCodeRepositories: (projectId: string) =>
    request<GitHubRepositoryListResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/repositories`,
    ),

  githubCodeBranches: (projectId: string, repo: string) =>
    request<GitHubBranchListResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/branches?repo=${encodeURIComponent(repo)}`,
    ),

  githubCodeFiles: (
    projectId: string,
    params: { repo: string; branch: string; path?: string; search?: string | null },
  ) => {
    const query = new URLSearchParams({
      repo: params.repo,
      branch: params.branch,
    });
    if (params.path) query.set("path", params.path);
    if (params.search) query.set("search", params.search);
    return request<GitHubCodeDirectoryResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/files?${query.toString()}`,
    );
  },

  githubCodeFile: (
    projectId: string,
    params: { repo: string; branch: string; path: string },
  ) => {
    const query = new URLSearchParams({
      repo: params.repo,
      branch: params.branch,
      path: params.path,
    });
    return request<GitHubCodeFile>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/file?${query.toString()}`,
    );
  },

  createGitHubCodeProposal: (
    projectId: string,
    payload: {
      repo_full_name: string;
      branch: string;
      path: string;
      instruction: string;
      parent_id?: string | null;
      create_new?: boolean;
    },
  ) =>
    request<GitHubCodeProposal>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/proposals`,
      { method: "POST", body: JSON.stringify(payload) },
    ),

  githubCodeProposals: (projectId: string, limit = 25) =>
    request<GitHubCodeProposalListResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/proposals?limit=${limit}`,
    ),

  githubCodeProposal: (projectId: string, proposalId: string) =>
    request<GitHubCodeProposal>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/proposals/${encodeURIComponent(proposalId)}`,
    ),

  validateGitHubCodeProposal: (projectId: string, proposalId: string) =>
    request<GitHubCodeProposal>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/proposals/${encodeURIComponent(proposalId)}/validate`,
      { method: "POST" },
    ),

  rejectGitHubCodeProposal: (
    projectId: string,
    proposalId: string,
    reason?: string | null,
  ) =>
    request<GitHubCodeProposal>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/proposals/${encodeURIComponent(proposalId)}/reject`,
      { method: "POST", body: JSON.stringify({ reason: reason || null }) },
    ),

  commitGitHubCodeProposal: (
    projectId: string,
    proposalId: string,
    payload: {
      commit_message?: string | null;
      create_pull_request: boolean;
      pr_title?: string | null;
      pr_body?: string | null;
    },
  ) =>
    request<GitHubCodeProposal>(
      `/api/projects/${encodeURIComponent(projectId)}/github/code/proposals/${encodeURIComponent(proposalId)}/commit`,
      { method: "POST", body: JSON.stringify(payload) },
    ),

  projectActivity: (projectId: string) =>
    request<AuditListResponse>(
      `/api/projects/${encodeURIComponent(projectId)}/activity`,
    ),

  generateReport: (conversationId: string, title?: string) =>
    request<ReportResponse>("/api/reports/generate", {
      method: "POST",
      body: JSON.stringify({ conversation_id: conversationId, title: title || null }),
    }),

  exportDocx: (payload: { markdown: string; title?: string | null; filename?: string | null }) =>
    requestBlob("/api/exports/docx", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  incidentConfig: () => request<IncidentConfig>("/api/incidents/config"),

  incidents: (params: IncidentListParams = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "") {
        query.set(key, String(value));
      }
    });
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return request<IncidentListResponse>(`/api/incidents${suffix}`);
  },

  incident: (id: string) =>
    request<IncidentRecord>(`/api/incidents/${encodeURIComponent(id)}`),

  incidentDashboard: () =>
    request<IncidentDashboardResponse>("/api/incidents/dashboard"),

  analyzeIncident: (payload: {
    short_description?: string;
    description: string;
    caller?: string | null;
    category?: string | null;
    cmdb_ci?: string | null;
    assignment_group?: string | null;
  }) =>
    request<IncidentAnalysis>("/api/incidents/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  searchSimilarIncidents: (query: string, topK = 3) =>
    request<{ items: IncidentAnalysis["similar_incidents"]; total: number; demo_mode: boolean }>(
      "/api/incidents/search-similar",
      { method: "POST", body: JSON.stringify({ query, top_k: topK }) },
    ),

  previewIncident: (payload: IncidentCreatePayload) =>
    request<IncidentPreviewResponse>("/api/incidents/preview", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createIncident: (payload: IncidentCreatePayload) =>
    request<IncidentCreateResponse>("/api/incidents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateIncident: (id: string, payload: Partial<IncidentCreatePayload>) =>
    request<IncidentRecord>(`/api/incidents/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  uploadIncidentWorkbook: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<IncidentUploadResponse>("/api/incidents/upload-excel", {
      method: "POST",
      body: form,
    });
  },

  importIncidentFromGitHub: (payload: { repository_url: string; branch?: string; path?: string }) =>
    request<IncidentUploadResponse>("/api/incidents/import-github", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  uploadIncidentWorkbookToGitHub: (file: File, path = "") => {
    const form = new FormData();
    form.append("file", file);
    form.append("path", path);
    return request<IncidentUploadResponse>("/api/incidents/upload-github", {
      method: "POST",
      body: form,
    });
  },

  exportIncidents: () => requestBlob("/api/incidents/export"),

  sqlDatabase: () => request<SQLDatabaseInfo>("/api/sql-assistant/database"),
  sqlExplorer: () => request<SQLExplorerResponse>("/api/sql-assistant/explorer"),
  sqlTableSchema: (name: string) => request<Record<string, unknown>>(`/api/sql-assistant/tables/${encodeURIComponent(name)}/schema`),
  sqlRelationships: () => request<{ items: Record<string, unknown>[] }>("/api/sql-assistant/relationships"),
  sqlAsk: (prompt: string, executeSelect = true) => request<SQLAssistantResponse>("/api/sql-assistant/ask", { method: "POST", body: JSON.stringify({ prompt, execute_select: executeSelect }) }),
  sqlGenerate: (prompt: string) => request<SQLAssistantResponse>("/api/sql-assistant/generate-sql", { method: "POST", body: JSON.stringify({ prompt }) }),
  sqlValidate: (sql: string) => request<SQLInspection>("/api/sql-assistant/validate-sql", { method: "POST", body: JSON.stringify({ sql }) }),
  sqlPreview: (sql: string, parameters: Record<string, unknown> = {}) => request<{ inspection: SQLInspection; result?: import("../types").SQLResult | null; approval_id?: string | null; backup_available: boolean; message: string }>("/api/sql-assistant/preview", { method: "POST", body: JSON.stringify({ sql, parameters }) }),
  sqlApprove: (approvalId: string) => request<SQLAssistantResponse>("/api/sql-assistant/approve", { method: "POST", body: JSON.stringify({ approval_id: approvalId }) }),
  sqlExecute: (sql: string) => request<SQLAssistantResponse>("/api/sql-assistant/execute", { method: "POST", body: JSON.stringify({ sql }) }),
  sqlBackup: () => request<{ filename: string; message: string }>("/api/sql-assistant/backup", { method: "POST" }),
  sqlScripts: () => request<{ items: import("../types").SQLExplorerItem[] }>("/api/sql-assistant/scripts"),
  sqlSaveScript: (payload: { name: string; description: string; sql_text: string }) => request<{ name: string; message: string }>("/api/sql-assistant/scripts", { method: "POST", body: JSON.stringify(payload) }),

  codingAgentConnection: () =>
    request<CodingAgentConnectionInfo>("/api/coding-agent/connection"),

  saveCodingAgentConnection: (payload: {
    token?: string;
    repo_full_name?: string;
    branch?: string;
  }) =>
    request<CodingAgentConnectionInfo>("/api/coding-agent/connection", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  codingAgentRepos: () =>
    request<GitHubRepositoryListResponse>("/api/coding-agent/repos"),

  codingAgentBranches: (repo: string) =>
    request<GitHubBranchListResponse>(
      `/api/coding-agent/repos/branches?repo=${encodeURIComponent(repo)}`,
    ),

  codingAgentImport: (payload: { repo_full_name: string; branch: string }) =>
    request<CodingAgentResponse>("/api/coding-agent/import", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  codingAgentWorkspaces: () =>
    request<CodingAgentWorkspaceListResponse>("/api/coding-agent/workspaces"),

  codingAgentWorkspace: (workspaceId: string) =>
    request<CodingAgentWorkspaceInfo>(
      `/api/coding-agent/workspaces/${encodeURIComponent(workspaceId)}`,
    ),

  codingAgentFiles: (workspaceId: string, search = "") => {
    const query = search.trim()
      ? `?search=${encodeURIComponent(search.trim())}`
      : "";
    return request<CodingAgentFileListResponse>(
      `/api/coding-agent/workspaces/${encodeURIComponent(workspaceId)}/files${query}`,
    );
  },

  codingAgentFile: (workspaceId: string, path: string) =>
    request<CodingAgentFileResponse>(
      `/api/coding-agent/workspaces/${encodeURIComponent(workspaceId)}/file?path=${encodeURIComponent(path)}`,
    ),

  codingAgentProposeEdit: (
    workspaceId: string,
    payload: {
      path: string;
      instruction?: string;
      proposed_content?: string;
      explanation?: string;
    },
  ) =>
    request<CodingAgentResponse>(
      `/api/coding-agent/workspaces/${encodeURIComponent(workspaceId)}/edits`,
      { method: "POST", body: JSON.stringify(payload) },
    ),

  codingAgentPreviewExport: (
    workspaceId: string,
    payload: { commit_message?: string; branch?: string; create_pull_request: boolean },
  ) =>
    request<CodingAgentResponse>(
      `/api/coding-agent/workspaces/${encodeURIComponent(workspaceId)}/export/preview`,
      { method: "POST", body: JSON.stringify(payload) },
    ),

  codingAgentApprove: (approvalId: string) =>
    request<CodingAgentResponse>("/api/coding-agent/approve", {
      method: "POST",
      body: JSON.stringify({ approval_id: approvalId }),
    }),

  codingAgentReject: (approvalId: string, reason?: string) =>
    request<CodingAgentResponse>("/api/coding-agent/reject", {
      method: "POST",
      body: JSON.stringify({ approval_id: approvalId, reason }),
    }),

  codingAgentPending: (workspaceId?: string) => {
    const query = workspaceId
      ? `?workspace_id=${encodeURIComponent(workspaceId)}`
      : "";
    return request<CodingAgentPendingListResponse>(
      `/api/coding-agent/pending${query}`,
    );
  },

  codingAgentHistory: () =>
    request<CodingAgentHistoryResponse>("/api/coding-agent/history"),

  converterSupported: () => request<ConverterCapabilities>("/api/converter/supported"),

  convertFile: (payload: {
    file: File;
    sourceFormat?: ConversionFormat | null;
    targetFormat: ConversionFormat;
    options?: Record<string, boolean>;
    instructions?: string;
  }) => {
    const form = new FormData();
    form.append("file", payload.file);
    form.append("target_format", payload.targetFormat);
    if (payload.sourceFormat) form.append("source_format", payload.sourceFormat);
    if (payload.options && Object.keys(payload.options).length > 0) {
      form.append("options", JSON.stringify(payload.options));
    }
    if (payload.instructions?.trim()) form.append("instructions", payload.instructions.trim());
    return request<ConvertResponse>("/api/converter/convert", { method: "POST", body: form });
  },

  conversionStatus: (jobId: string) =>
    request<ConversionStatusResponse>(`/api/converter/status/${encodeURIComponent(jobId)}`),

  downloadConversion: (fileId: string) =>
    requestBlob(`/api/converter/download/${encodeURIComponent(fileId)}`),
};
