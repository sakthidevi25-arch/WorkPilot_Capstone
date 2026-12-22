export type TaskMode =
  | "auto"
  | "project_docs"
  | "code_assistant"
  | "incident"
  | "tests"
  | "documentation"
  | "reports"
  | "converter";

export interface SQLInspection {
  sql: string;
  operation: string;
  is_read_only: boolean;
  requires_confirmation: boolean;
  destructive: boolean;
  valid: boolean;
  error?: string | null;
}

export interface SQLResult {
  columns: string[];
  rows: Record<string, unknown>[];
  affected_rows: number;
  execution_ms: number;
}

export interface SQLAssistantResponse {
  intent: string;
  message: string;
  sql?: string | null;
  inspection?: SQLInspection | null;
  result?: SQLResult | null;
  approval_id?: string | null;
  demo_mode: boolean;
}

export interface SQLExplorerItem {
  name: string;
  table_name?: string;
  definition?: string;
  description?: string;
  sql_text?: string;
  updated_at?: string;
}

export interface SQLExplorerResponse {
  tables: SQLExplorerItem[];
  views: SQLExplorerItem[];
  indexes: SQLExplorerItem[];
  triggers: SQLExplorerItem[];
  scripts: SQLExplorerItem[];
}

export interface SQLDatabaseInfo {
  provider: string;
  name: string;
  path: string;
  sqlite_version: string;
  integrity: string;
  foreign_keys: boolean;
}

export type ToolStatus = "success" | "error" | "skipped";

export interface Citation {
  source_id: string;
  project_id?: string | null;
  filename: string;
  page?: number | null;
  section?: string | null;
  chunk_index?: number | null;
  excerpt: string;
  score: number;
  embedding_backend: string;
}

export interface ToolExecution {
  tool: string;
  status: ToolStatus;
  summary: string;
  duration_ms: number;
  error?: string | null;
  details: Record<string, unknown>;
}

export interface MessageAttachmentMeta {
  id: string;
  filename: string;
  file_type?: string;
  destination: AttachmentDestination;
}

export interface MessageMetadata {
  intent?: string;
  tool_executions?: ToolExecution[];
  citations?: Citation[];
  followups?: string[];
  warnings?: string[];
  demo_mode?: boolean;
  llm_mode?: string;
  report?: boolean;
  filename?: string;
  error?: string;
  attachments?: MessageAttachmentMeta[];
  github_proposal?: GitHubCodeProposal;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | string;
  content: string;
  task_mode: TaskMode | string;
  metadata: MessageMetadata;
  created_at: string;
  pending?: boolean;
}

export interface ChatResponse {
  conversation_id: string;
  conversation_title: string;
  task_mode: string;
  message: ChatMessage;
  tool_executions: ToolExecution[];
  citations: Citation[];
  followups: string[];
  warnings: string[];
  demo_mode: boolean;
  llm_mode: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  project_id?: string | null;
  workspace: string;
  task_mode: string;
  preview?: string | null;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ChatMessage[];
}

export interface ConversationListResponse {
  items: ConversationSummary[];
  total: number;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  app: string;
  version: string;
  environment: string;
  llm_mode: string;
  llm_configured: boolean;
  demo_mode: boolean;
  database: string;
  vector_store: string;
}

export type DocumentStatus =
  | "uploaded"
  | "processing"
  | "indexed"
  | "sync_pending"
  | "failed";

export type DocumentSource = "upload" | "github";

export type AttachmentDestination = "temporary" | "project" | "github";
export type AttachmentStatus = "processing" | "ready" | "indexed" | "failed";

export interface ChatAttachmentInfo {
  id: string;
  filename: string;
  file_type: string;
  size_bytes: number;
  project_id: string;
  project_name: string;
  destination: AttachmentDestination;
  status: AttachmentStatus;
  document?: DocumentInfo | null;
  duplicate: boolean;
  message: string;
  error_message?: string | null;
  expires_at?: string | null;
  github_repo?: string | null;
  github_branch?: string | null;
  github_path?: string | null;
  github_commit_sha?: string | null;
  github_error?: string | null;
  created_at?: string | null;
}

export interface ChatAttachmentListResponse {
  items: ChatAttachmentInfo[];
  total: number;
}

export interface ChatAttachmentOptions {
  project_id: string;
  project_name: string;
  project_slug: string;
  github_connected: boolean;
  github_repo?: string | null;
  github_branch?: string | null;
  allowed_extensions: string[];
  max_upload_mb: number;
  temporary_retention_hours: number;
}

export interface DocumentInfo {
  source_id: string;
  project_id?: string | null;
  filename: string;
  file_type: string;
  source?: DocumentSource;
  status?: DocumentStatus;
  storage_status?: string;
  index_status?: string;
  chunks: number;
  pages?: number | null;
  size_bytes?: number;
  version?: number;
  uploaded_at?: string | null;
  updated_at?: string | null;
  indexed_at?: string | null;
  error_message?: string | null;
  github_repo?: string | null;
  github_branch?: string | null;
  github_path?: string | null;
  github_sha?: string | null;
  github_blob_sha?: string | null;
  github_error?: string | null;
  embedding_backend: string;
}

export interface DocumentStatusCounts {
  uploaded: number;
  processing: number;
  indexed: number;
  sync_pending: number;
  failed: number;
}

export interface DocumentListResponse {
  items: DocumentInfo[];
  total: number;
  project_id?: string | null;
  status_counts?: DocumentStatusCounts;
  embedding_backend: string;
  demo_mode: boolean;
}

export interface IngestResponse {
  document: DocumentInfo;
  duplicate: boolean;
  message: string;
  demo_mode: boolean;
}

export interface BatchIngestResponse {
  items: IngestResponse[];
  total: number;
  failed: number;
  errors: string[];
  demo_mode: boolean;
}

export type ProjectRole = "viewer" | "editor" | "owner" | "admin";

export interface UserInfo {
  id: string;
  email: string;
  display_name: string;
  role: "admin" | "member";
}

export interface ProjectInfo {
  id: string;
  name: string;
  slug: string;
  description: string;
  role: ProjectRole;
  document_count: number;
  indexed_count: number;
  github_connected: boolean;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ProjectListResponse {
  items: ProjectInfo[];
  total: number;
}

export type GitHubConnectionStatus = "unverified" | "validated" | "failed";

export interface GitHubConfigInfo {
  connected: boolean;
  repo_full_name?: string | null;
  branch?: string | null;
  root_path?: string | null;
  account?: string | null;
  enabled: boolean;
  token_configured: boolean;
  validated: boolean;
  validation_status: GitHubConnectionStatus;
  last_validated_at?: string | null;
  last_validation_error?: string | null;
  permissions: Record<string, boolean>;
  last_synced_at?: string | null;
  last_commit_sha?: string | null;
  last_error?: string | null;
}

export interface GitHubValidationRequest {
  repo_full_name?: string | null;
  branch?: string | null;
  root_path?: string | null;
  token?: string | null;
}

export interface GitHubValidationResponse {
  valid: boolean;
  status: "validated" | "failed";
  message: string;
  error_code?: string | null;
  repo_full_name?: string | null;
  account?: string | null;
  branch?: string | null;
  default_branch?: string | null;
  root_path?: string | null;
  permissions: Record<string, boolean>;
  checks: GitHubValidationCheck[];
  last_validated_at?: string | null;
}

export interface GitHubSyncResponse {
  status: "completed" | "failed";
  added: number;
  updated: number;
  unchanged: number;
  deleted: number;
  failed: number;
  commit_sha?: string | null;
  message: string;
  errors: string[];
}

export interface GitHubCodeConnection {
  connected: boolean;
  enabled: boolean;
  repo_full_name?: string | null;
  branch?: string | null;
  root_path?: string | null;
  account?: string | null;
  token_configured: boolean;
  validated: boolean;
  validation_status: GitHubConnectionStatus;
  last_validated_at?: string | null;
  demo_mode: boolean;
}

export interface GitHubRepositoryInfo {
  full_name: string;
  name: string;
  default_branch: string;
  private: boolean;
  html_url?: string | null;
  configured: boolean;
}

export interface GitHubRepositoryListResponse {
  items: GitHubRepositoryInfo[];
  total: number;
  configured_repo?: string | null;
  configured_branch?: string | null;
}

export interface GitHubBranchInfo {
  name: string;
  commit_sha?: string | null;
  protected: boolean;
}

export interface GitHubBranchListResponse {
  items: GitHubBranchInfo[];
  total: number;
  default_branch?: string | null;
}

export interface GitHubCodeEntry {
  name: string;
  path: string;
  type: "file" | "dir";
  size_bytes: number;
  sha?: string | null;
}

export interface GitHubCodeDirectoryResponse {
  repo_full_name: string;
  branch: string;
  path: string;
  items: GitHubCodeEntry[];
  total: number;
  search?: string | null;
  truncated: boolean;
}

export interface GitHubCodeFile {
  repo_full_name: string;
  branch: string;
  path: string;
  name: string;
  language: string;
  content: string;
  sha: string;
  commit_sha: string;
  size_bytes: number;
  line_count: number;
  encoding: string;
  newline: string;
  truncated: boolean;
}

export type GitHubValidationStatus = "passed" | "failed" | "skipped" | "warning";

export interface GitHubValidationCheck {
  name: string;
  status: GitHubValidationStatus;
  detail: string;
  command?: string | null;
}

export type GitHubProposalStatus = "proposed" | "committed" | "rejected" | "conflict";

export interface GitHubCodeProposal {
  id: string;
  project_id: string;
  conversation_id?: string | null;
  parent_id?: string | null;
  repo_full_name: string;
  base_branch: string;
  file_path: string;
  language: string;
  instruction: string;
  original_content: string;
  proposed_content: string;
  diff: string;
  explanation: string;
  change_summary: string[];
  validation_results: GitHubValidationCheck[];
  status: GitHubProposalStatus;
  encoding: string;
  newline: string;
  base_blob_sha: string;
  base_commit_sha: string;
  is_new_file?: boolean;
  feature_branch?: string | null;
  commit_sha?: string | null;
  commit_url?: string | null;
  file_url?: string | null;
  pr_url?: string | null;
  pr_number?: number | null;
  pr_error?: string | null;
  review_note?: string | null;
  conflict_detail?: string | null;
  added_lines: number;
  removed_lines: number;
  changed_lines: number;
  created_at: string;
  updated_at?: string | null;
  committed_at?: string | null;
}

export interface GitHubCodeProposalListResponse {
  items: GitHubCodeProposal[];
  total: number;
}

export interface AuditEntry {
  id: string;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  detail: string;
  user_email?: string | null;
  created_at: string;
}

export interface AuditListResponse {
  items: AuditEntry[];
  total: number;
}

export interface ToolInfo {
  name: string;
  description: string;
  task_modes: string[];
  input_schema: Record<string, unknown>;
  requires_llm: boolean;
  available: boolean;
  demo_mode: boolean;
}

export interface ToolListResponse {
  items: ToolInfo[];
}

export interface ReportResponse {
  filename: string;
  title: string;
  markdown: string;
  demo_mode: boolean;
}

export type ConversionFormat = "docx" | "xlsx" | "pptx" | "pdf";

export interface ConversionFormatInfo {
  id: ConversionFormat;
  label: string;
  extension: string;
  mime_type: string;
}

export interface ConversionSupport {
  source: ConversionFormat;
  target: ConversionFormat;
  label: string;
  description: string;
}

export interface ConverterCapabilities {
  formats: ConversionFormatInfo[];
  conversions: ConversionSupport[];
  max_upload_mb: number;
  max_output_mb: number;
  retention_hours: number;
}

export interface ConvertResponse {
  job_id: string;
  file_id: string;
  status: "completed";
  output_filename: string;
  source_filename: string;
  source_format: ConversionFormat;
  target_format: ConversionFormat;
  size_bytes: number;
  summary: string;
  warnings: string[];
  details: Record<string, unknown>;
  download_url: string;
  created_at: string;
}

export interface ConversionStatusResponse {
  job_id: string;
  status: "completed" | "not_found";
  file_id?: string | null;
  output_filename?: string | null;
  target_format?: ConversionFormat | null;
  size_bytes?: number | null;
  summary?: string | null;
  warnings: string[];
  created_at?: string | null;
}

export interface IncidentRecord {
  id: string;
  number: string;
  short_description: string;
  description: string;
  category: string;
  subcategory?: string | null;
  severity: string;
  priority: string;
  state: string;
  impact: string;
  urgency: string;
  assignment_group: string;
  assigned_to?: string | null;
  caller: string;
  cmdb_ci?: string | null;
  resolution_notes?: string | null;
  work_notes?: string | null;
  comments?: string | null;
  sla_breached: boolean;
  source: string;
  mode: string;
  servicenow_sys_id?: string | null;
  servicenow_number?: string | null;
  source_file?: string | null;
  opened_at?: string | null;
  updated_at?: string | null;
  resolved_at?: string | null;
  created_at?: string | null;
}

export interface IncidentListResponse {
  items: IncidentRecord[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface IncidentMetric {
  label: string;
  value: number;
  hint: string;
}

export interface IncidentChartPoint {
  label: string;
  value: number;
}

export interface IncidentTrendPoint {
  date: string;
  opened: number;
  resolved: number;
}

export interface IncidentDashboardResponse {
  metrics: IncidentMetric[];
  by_severity: IncidentChartPoint[];
  by_priority: IncidentChartPoint[];
  by_state: IncidentChartPoint[];
  by_group: IncidentChartPoint[];
  trend: IncidentTrendPoint[];
  total: number;
  open_count: number;
  sla_breached: number;
  demo_mode: boolean;
  source_file?: string | null;
}

export interface SimilarIncident {
  number: string;
  short_description: string;
  description: string;
  category: string;
  severity: string;
  priority: string;
  state: string;
  assignment_group: string;
  resolution_notes?: string | null;
  similarity: number;
}

export interface IncidentAnalysis {
  short_description: string;
  description: string;
  category: string;
  subcategory?: string | null;
  severity: string;
  impact: string;
  urgency: string;
  priority: string;
  assignment_group: string;
  suggested_resolution: string;
  suggested_work_notes: string;
  reasoning: string;
  similar_incidents: SimilarIncident[];
  demo_mode: boolean;
  provider: string;
  warnings: string[];
}

export interface IncidentCreatePayload {
  short_description: string;
  description: string;
  caller: string;
  category: string;
  subcategory?: string | null;
  cmdb_ci?: string | null;
  severity: string;
  priority: string;
  state: string;
  impact: string;
  urgency: string;
  assignment_group: string;
  assigned_to?: string | null;
  work_notes?: string | null;
  comments?: string | null;
  confirm?: boolean;
}

export interface IncidentCreateResponse {
  incident: IncidentRecord;
  servicenow_created: boolean;
  servicenow_number?: string | null;
  message: string;
  mode: string;
  demo_mode: boolean;
  warnings: string[];
}

export interface IncidentPreviewResponse {
  payload: Record<string, unknown>;
  mode: string;
  ready: boolean;
  message: string;
  warnings: string[];
}

export interface IncidentUploadResponse {
  imported: number;
  updated: number;
  skipped: number;
  total: number;
  errors: string[];
  source_file?: string | null;
  demo_mode: boolean;
}

export interface IncidentConfig {
  mode: string;
  servicenow_connected: boolean;
  instance_url?: string | null;
  auth_mode: string;
  seed_file?: string | null;
  seed_loaded: boolean;
  record_count: number;
  demo_mode: boolean;
}

export interface IncidentListParams {
  search?: string;
  state?: string;
  severity?: string;
  priority?: string;
  assignment_group?: string;
  assigned_to?: string;
  open_only?: boolean;
  resolved_only?: boolean;
  page?: number;
  page_size?: number;
}

export interface CodingAgentConnectionInfo {
  token_configured: boolean;
  repo_full_name?: string | null;
  branch?: string | null;
  source: "stored" | "env" | "none";
  demo_mode: boolean;
}

export interface CodingAgentLastExport {
  feature_branch: string;
  commit_sha?: string | null;
  commit_url?: string | null;
  pr_url?: string | null;
  exported_at: string;
}

export interface CodingAgentWorkspaceInfo {
  id: string;
  repo_full_name: string;
  branch: string;
  commit_sha: string;
  created_at: string;
  updated_at: string;
  file_count: number;
  changed_count: number;
  last_export?: CodingAgentLastExport | null;
}

export interface CodingAgentWorkspaceListResponse {
  items: CodingAgentWorkspaceInfo[];
  total: number;
}

export interface CodingAgentFileInfo {
  path: string;
  name: string;
  language: string;
  size_bytes: number;
  changed: boolean;
}

export interface CodingAgentFileListResponse {
  workspace_id: string;
  items: CodingAgentFileInfo[];
  total: number;
  changed: number;
}

export interface CodingAgentFileResponse {
  workspace_id: string;
  path: string;
  name: string;
  language: string;
  content: string;
  original_content: string;
  changed: boolean;
  encoding: string;
  newline: string;
  size_bytes: number;
  line_count: number;
}

export interface CodingAgentEditProposalInfo {
  id: string;
  workspace_id: string;
  path: string;
  language: string;
  instruction: string;
  source: "ai" | "manual";
  explanation: string;
  original_content: string;
  proposed_content: string;
  diff: string;
  added_lines: number;
  removed_lines: number;
  changed_lines: number;
  validation_results: GitHubValidationCheck[];
  status: "proposed" | "applied" | "rejected";
  review_note?: string | null;
  created_at: string;
  applied_at?: string | null;
}

export interface CodingAgentChangeInfo {
  path: string;
  status: "modified" | "added" | "deleted";
  diff: string;
  added_lines: number;
  removed_lines: number;
  changed_lines: number;
  truncated: boolean;
}

export interface CodingAgentExportPreview {
  approval_id?: string | null;
  workspace_id: string;
  repo_full_name: string;
  base_branch: string;
  feature_branch: string;
  create_pull_request: boolean;
  commit_message: string;
  changes: CodingAgentChangeInfo[];
  message: string;
}

export interface CodingAgentExportResult {
  approval_id?: string | null;
  workspace_id: string;
  repo_full_name: string;
  base_branch: string;
  feature_branch: string;
  commit_sha?: string | null;
  commit_url?: string | null;
  pr_url?: string | null;
  pr_number?: number | null;
  pr_error?: string | null;
  files: string[];
  file_commit_shas: Record<string, string>;
  message: string;
}

export interface CodingAgentPendingInfo {
  id: string;
  kind: "edit" | "export";
  workspace_id: string;
  status: string;
  summary: string;
  created_at: string;
}

export interface CodingAgentPendingListResponse {
  items: CodingAgentPendingInfo[];
  total: number;
}

export interface CodingAgentHistoryItem {
  id: string;
  user_email: string;
  workspace_id: string;
  operation: string;
  status: string;
  path: string;
  detail: string;
  created_at: string;
}

export interface CodingAgentHistoryResponse {
  items: CodingAgentHistoryItem[];
  total: number;
}

export interface CodingAgentResponse {
  intent: string;
  message: string;
  approval_id?: string | null;
  workspace?: CodingAgentWorkspaceInfo | null;
  edit?: CodingAgentEditProposalInfo | null;
  file?: CodingAgentFileResponse | null;
  export_preview?: CodingAgentExportPreview | null;
  export_result?: CodingAgentExportResult | null;
  demo_mode: boolean;
}
