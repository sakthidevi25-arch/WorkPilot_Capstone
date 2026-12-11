import {
  AlertTriangle,
  BookOpen,
  ClipboardList,
  Code2,
  FileSpreadsheet,
  FileText,
  FlaskConical,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import type { ConverterCapabilities, TaskMode } from "../types";

export interface TaskModeOption {
  id: TaskMode;
  label: string;
  shortLabel: string;
  description: string;
  icon: LucideIcon;
  accent: string;
}

export const TASK_MODES: TaskModeOption[] = [
  {
    id: "auto",
    label: "Auto Assist",
    shortLabel: "Auto",
    description: "Routes each request to the right workflow automatically.",
    icon: Sparkles,
    accent: "bg-brand-100 text-brand-600",
  },
  {
    id: "project_docs",
    label: "Project Documentation",
    shortLabel: "Project docs",
    description: "Answers grounded in your indexed project documents.",
    icon: BookOpen,
    accent: "bg-brand-100 text-brand-600",
  },
  {
    id: "code_assistant",
    label: "Code Assistant",
    shortLabel: "Code",
    description: "Explains code, flags risks and suggests refactors.",
    icon: Code2,
    accent: "bg-sky-100 text-sky-600",
  },
  {
    id: "incident",
    label: "Incident Investigation",
    shortLabel: "Incident",
    description: "Triages API failures from evidence you provide.",
    icon: AlertTriangle,
    accent: "bg-coral-100 text-coral-600",
  },
  {
    id: "tests",
    label: "Test Generation",
    shortLabel: "Tests",
    description: "Generates xUnit, pytest or Vitest test suites.",
    icon: FlaskConical,
    accent: "bg-teal-100 text-teal-600",
  },
  {
    id: "documentation",
    label: "Documentation Generator",
    shortLabel: "Docs",
    description: "Creates READMEs, API docs, runbooks and RFCs.",
    icon: FileText,
    accent: "bg-amber-100 text-amber-600",
  },
  {
    id: "reports",
    label: "Engineering Reports",
    shortLabel: "Reports",
    description: "Turns evidence into a structured engineering report.",
    icon: ClipboardList,
    accent: "bg-violet-100 text-violet-600",
  },
  {
    id: "converter",
    label: "File Converter",
    shortLabel: "Converter",
    description: "Converts Word, Excel, PowerPoint and PDF files safely.",
    icon: FileSpreadsheet,
    accent: "bg-rose-100 text-rose-600",
  },
];

export const MODE_MAP = Object.fromEntries(
  TASK_MODES.map((mode) => [mode.id, mode]),
) as Record<TaskMode, TaskModeOption>;

export const WORKSPACES = [
  "WorkPilot Capstone",
  "Platform Sandbox",
  "Personal Scratchpad",
];

export interface WelcomeCard {
  title: string;
  description: string;
  mode: TaskMode;
  prompt: string;
  icon: LucideIcon;
  gradient: string;
}

export const WELCOME_CARDS: WelcomeCard[] = [
  {
    title: "Project Documentation",
    description: "Search indexed architecture docs, RFCs and runbooks with citations.",
    mode: "project_docs",
    prompt: "What does the architecture documentation say about authentication and authorization?",
    icon: BookOpen,
    gradient: "bg-brand-100 text-brand-600",
  },
  {
    title: "Code Assistant",
    description: "Explain code, identify risks, and suggest clean refactors.",
    mode: "code_assistant",
    prompt:
      "Explain this code, identify potential bugs or security issues, and suggest refactors:\n```python\ndef load_user(user_id, db):\n    query = f\"SELECT * FROM users WHERE id = {user_id}\"\n    return db.execute(query).fetchone()\n```",
    icon: Code2,
    gradient: "bg-sky-100 text-sky-600",
  },
  {
    title: "Incident Investigation",
    description: "Triage failures with evidence-based analysis and next steps.",
    mode: "incident",
    prompt:
      "Investigate this API failure:\n- Endpoint: GET /api/orders/{id}\n- Status: 500\n- Error: System.NullReferenceException: Object reference not set to an instance of an object.\n- Expected: order details should load for an authorized customer.",
    icon: AlertTriangle,
    gradient: "bg-coral-100 text-coral-600",
  },
  {
    title: "Test Generation",
    description: "Generate edge-case focused tests with mocks and coverage notes.",
    mode: "tests",
    prompt:
      "Generate unit tests for this code, including edge cases and dependency failures:\n```python\nclass PricingService:\n    def total(self, items):\n        return sum(item.price * item.quantity for item in items)\n```",
    icon: FlaskConical,
    gradient: "bg-teal-100 text-teal-600",
  },
  {
    title: "Documentation Generator",
    description: "Draft READMEs, API docs, runbooks, and RFCs quickly.",
    mode: "documentation",
    prompt: "Write a README for the Orders API service, including setup, configuration and troubleshooting sections.",
    icon: FileText,
    gradient: "bg-amber-100 text-amber-600",
  },
  {
    title: "Engineering Reports",
    description: "Turn evidence into a structured report with risks and actions.",
    mode: "reports",
    prompt:
      "Summarize this engineering issue as a report with evidence, recommendations, risks and next steps: intermittent checkout failures caused by a downstream inventory timeout.",
    icon: ClipboardList,
    gradient: "bg-violet-100 text-violet-600",
  },
  {
    title: "File Converter",
    description: "Convert Word, Excel, PowerPoint and PDF files with secure, deterministic output.",
    mode: "converter",
    prompt: "Open the file converter to turn a document into another supported format.",
    icon: FileSpreadsheet,
    gradient: "bg-rose-100 text-rose-600",
  },
];

export const FALLBACK_CONVERTER_CAPABILITIES: ConverterCapabilities = {
  formats: [
    {
      id: "docx",
      label: "Word document",
      extension: ".docx",
      mime_type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    },
    {
      id: "xlsx",
      label: "Excel workbook",
      extension: ".xlsx",
      mime_type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    },
    {
      id: "pptx",
      label: "PowerPoint presentation",
      extension: ".pptx",
      mime_type: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    },
    {
      id: "pdf",
      label: "PDF document",
      extension: ".pdf",
      mime_type: "application/pdf",
    },
  ],
  conversions: [
    { source: "docx", target: "xlsx", label: "Word → Excel", description: "Headings, paragraphs and tables become worksheet rows." },
    { source: "xlsx", target: "pptx", label: "Excel → PowerPoint", description: "Sheets become branded slide sections and tables." },
    { source: "docx", target: "pptx", label: "Word → PowerPoint", description: "Headings and paragraphs become a structured deck." },
    { source: "xlsx", target: "docx", label: "Excel → Word", description: "Each sheet becomes a heading followed by a data table." },
    { source: "pptx", target: "pdf", label: "PowerPoint → PDF", description: "Slides become readable PDF pages with notes." },
    { source: "docx", target: "pdf", label: "Word → PDF", description: "Headings, lists, tables and code blocks become PDF content." },
    { source: "xlsx", target: "pdf", label: "Excel → PDF", description: "Sheets become PDF tables with a branded header." },
    { source: "pdf", target: "docx", label: "PDF → Word", description: "Extracted text becomes structured Word paragraphs." },
    { source: "pdf", target: "xlsx", label: "PDF → Excel", description: "Detected tables and text lines become worksheet rows." },
    { source: "pptx", target: "docx", label: "PowerPoint → Word", description: "Slide titles, body text and notes become a Word outline." },
  ],
  max_upload_mb: 20,
  max_output_mb: 50,
  retention_hours: 24,
};

export const TOOL_LABELS: Record<string, string> = {
  search_project_docs: "Docs search",
  analyze_code: "Code analysis",
  investigate_api_failure: "Incident triage",
  generate_unit_tests: "Test generation",
  generate_documentation: "Docs generation",
  generate_engineering_report: "Report generation",
  convert_file: "File conversion",
};

export const MODE_PLACEHOLDERS: Record<TaskMode, string> = {
  auto: "Ask anything, paste code, or describe a failure…",
  project_docs: "Ask a question about your indexed project documents…",
  code_assistant: "Paste code (or attach a code file) to explain, review or refactor…",
  incident: "Paste the endpoint, status code, exception, stack trace or logs…",
  tests: "Paste the code you want unit tests for…",
  documentation: "Describe the document, API or guide you want to create…",
  reports: "Describe the issue or conversation to turn into an engineering report…",
  converter: "Upload a document to convert it…",
};

export const LOADING_LABELS: Record<TaskMode, string> = {
  auto: "Routing your request…",
  project_docs: "Searching your project documents…",
  code_assistant: "Analysing the code statically…",
  incident: "Correlating failure evidence…",
  tests: "Generating test cases…",
  documentation: "Drafting documentation…",
  reports: "Building the engineering report…",
  converter: "Converting your file…",
};

export const CODE_FILE_EXTENSIONS = [
  ".cs", ".cshtml", ".fs", ".fsx", ".vb",
  ".py", ".pyw", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".vue", ".svelte",
  ".java", ".kt", ".kts", ".scala", ".groovy",
  ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".m", ".mm",
  ".go", ".rs", ".rb", ".php", ".swift", ".dart", ".ex", ".exs", ".erl", ".hrl",
  ".lua", ".r", ".pl", ".pm", ".sh", ".bash", ".ps1", ".bat", ".cmd",
  ".html", ".css", ".scss", ".sass", ".less", ".xml", ".graphql", ".gql", ".proto",
  ".sql", ".tf", ".sol", ".asm", ".json", ".jsonc", ".yaml", ".yml", ".toml",
  ".txt", ".md",
];

export const DOCUMENT_FILE_EXTENSIONS = [
  ".txt",
  ".md",
  ".markdown",
  ".pdf",
  ".docx",
  ".xlsx",
  ".csv",
  ".json",
  ".yaml",
  ".yml",
];

export const ATTACHMENT_DESTINATIONS = [
  {
    id: "temporary" as const,
    label: "Use only in this conversation",
    description:
      "The agent can analyse it now. It is not added to Project Documents, GitHub or the shared knowledge base.",
  },
  {
    id: "project" as const,
    label: "Add to Project Knowledge Base",
    description:
      "Stores the original in WorkPilot storage, registers it in Project Documents and indexes it in ChromaDB for all authorized agents.",
  },
  {
    id: "github" as const,
    label: "Save to GitHub and Project Knowledge Base",
    description:
      "Uploads the original to the configured GitHub repository, registers it in Project Documents and indexes it in ChromaDB.",
  },
];
