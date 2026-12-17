# WorkPilot AI Project Context

## 1. Architecture and Technology Stack

WorkPilot AI is a local-first engineering assistant with a FastAPI backend and a React + TypeScript + Vite frontend.

- Backend: Python 3.12, FastAPI, SQLAlchemy 2, Pydantic v2, LangGraph, ChromaDB, OpenPyXL, HTTPX.
- Frontend: React 19, TypeScript, Vite 7, Tailwind CSS 3, Lucide React, Vitest and Testing Library.
- Persistence: SQLite by default under `backend/data/workpilot.db`; SQL Server is supported through `DATABASE_URL`.
- Retrieval: ChromaDB with Gemini embeddings when configured, otherwise deterministic local hash embeddings in demo mode.
- Runtime: local development uses FastAPI on port 8000 and Vite on port 5173.

The application is organized around a shared chat workspace and independently mounted feature modules. The Incident Management module is entered from the existing sidebar and exits back to chat without replacing the core application shell.

## 2. Backend and Frontend Structure

### Backend

- `backend/app/main.py`: application factory, lifespan initialization, middleware, exception handling and router registration.
- `backend/app/api/`: FastAPI routers for chat, conversations, projects, documents, GitHub, reports, converter, health and incidents.
- `backend/app/models/`: SQLAlchemy models and database setup, including `IncidentRecord`.
- `backend/app/schemas/`: request and response contracts, including incident schemas.
- `backend/app/services/`: persistence, identity/audit, embeddings, retrieval, LLM providers, ServiceNow, incident import and incident AI.
- `backend/app/rag/`: document and incident vector-store helpers and chunking.
- `backend/app/workflows/`: LangGraph routing and workflow execution.
- `backend/app/tools/`: registered specialist tools used by chat workflows.
- `backend/tests/`: backend pytest suite.

### Frontend

- `frontend/src/App.tsx`: shared app state, chat shell and feature entry points.
- `frontend/src/components/`: sidebar, chat, settings, knowledge, GitHub and converter components.
- `frontend/src/components/incidents/`: independent incident dashboard, list, create form, AI assistant, detail drawer, reports and scoped CSS.
- `frontend/src/lib/api.ts`: typed API client and local identity header handling.
- `frontend/src/types.ts`: shared TypeScript API types.
- `frontend/src/index.css`: existing application-wide theme; incident styling is scoped to `incidents.css`.

## 3. Existing AI Agents and Responsibilities

The registered specialist tools are:

- Auto Assist/routing: selects the appropriate workflow from the request.
- Project Documentation: analyzes indexed project material and produces documentation answers.
- Code Assistant: analyzes code and supports the existing GitHub proposal workflow.
- Incident Investigation: structured incident troubleshooting and evidence-based investigation.
- Test Generation: produces test plans and test content without executing untrusted code.
- Documentation Generator: generates documentation from supplied conversation/project context.
- Engineering Reports: produces downloadable engineering reports.
- File Converter: handles supported document conversion jobs.

Incident AI is implemented as a feature service rather than a new chat agent. It performs retrieval first, applies deterministic triage rules in demo mode, and uses the shared `LLMService` abstraction only in live mode.

## 4. Database and RAG Implementation

SQLAlchemy initializes the database schema during application startup. `IncidentRecord` stores historical Excel rows, locally created mock incidents and live ServiceNow records, including classification, assignment, SLA, timestamps and source metadata.

The incident vector store indexes normalized incident text using the existing embedding service. Similar incident searches return bounded historical evidence with similarity scores. Excel imports are idempotent by incident number and re-index touched records. Seed loading is automatic from `data/incidents/WorkPilot_Dummy_Production_Incidents.xlsx` outside test mode and does not block startup if the seed file is unavailable or invalid.

## 5. Current LLM Provider Configuration

The shared settings/provider layer supports Groq, OpenRouter and Gemini with configurable models, fallback ordering, bounded retries, timeout settings and in-memory prompt caching. `LLM_MODE=auto` uses live providers when a configured key/model exists and otherwise enters clearly labelled demo mode. Gemini is also used for embeddings when available; hash embeddings keep retrieval functional without a Gemini key.

Incident analysis uses one optional live JSON completion after historical retrieval. If no provider is available, or the provider fails, deterministic rules remain usable and the response reports the fallback.

## 6. Existing APIs and Integrations

Existing integrations include local chat/conversations, project documents and Chroma retrieval, GitHub repository browsing/edit proposals/commits, file conversion, DOCX export and local identity/audit logging.

Incident APIs are mounted under `/api/incidents`:

- `GET /config`: incident and ServiceNow mode/configuration summary.
- `GET /dashboard`: aggregate metrics, trends and breakdowns.
- `GET /`: searchable/filterable paginated incident list.
- `GET /{incident_id}` and `PUT /{incident_id}`: view and update incidents by database ID or incident number.
- `POST /upload-excel`: validate, import/update and index an XLSX workbook.
- `GET /export`: export current incidents to XLSX.
- `POST /analyze`: retrieve similar incidents and recommend classification, priority, assignment and resolution steps.
- `POST /search-similar`: direct historical incident search.
- `POST /preview`: map reviewed incident fields to a ServiceNow payload without creating a record.
- `POST /`: create after explicit confirmation.

ServiceNow starts in mock mode (`SERVICENOW_MODE=mock`). Live mode supports OAuth password grant or basic authentication and the Table API incident endpoint. Reference fields are resolved where possible and failures are surfaced as warnings.

## 7. Completed Features

### Core application

- Multi-mode chat with conversation persistence, attachments, citations, settings, tool execution status and reports.
- Multi-provider LLM configuration with demo fallback.
- Project documents and GitHub code editing workflows.
- File conversion and DOCX export.

### Incident Management

- Independent incident workspace entered from the existing navigation.
- Dashboard with totals, open/new/in-progress/resolved/critical/high-priority/SLA metrics, trends and breakdowns.
- Searchable, filterable and paginated incident list.
- Incident detail drawer with editable fields and update handling.
- Create flow with incident ID generation, description, category, impact, urgency, priority, status, assignment group/user, caller, CI and notes.
- Review/approve workflow using preview before creation.
- Automatic ingestion of the supplied production Excel workbook with aliases, validation, normalization, duplicate updates and re-indexing.
- AI assistant using historical RAG matches, classification, severity/priority suggestions, assignment group and resolution guidance.
- Mock ServiceNow creation and live REST integration extension point.
- Incident reports and XLSX export.
- Backend incident tests covering import/list/dashboard/export, historical analysis and confirmation-gated creation.

## 8. Current Implementation Status

The Incident Management implementation is present in the current worktree and is wired into both backend router registration and `App.tsx`. The supplied seed workbook is present at `data/incidents/WorkPilot_Dummy_Production_Incidents.xlsx`. The repository currently has broad uncommitted changes from the feature work; unrelated existing changes must not be reverted.

Verification completed for the current worktree: backend pytest passed with 128 tests, frontend Vitest passed with 14 tests, and `npm run build` completed successfully. Vite reports a non-blocking warning that the main JavaScript chunk is larger than 500 kB.

## 9. Pending Tasks and Known Issues

- Add or expand frontend-specific incident tests if coverage gaps are found.
- Validate live ServiceNow behavior against a real instance; mock mode is the reliable default.
- Validate SQL Server deployment separately; it is configured but not validated locally.
- Retrieval quality depends on the configured embedding backend and the quality/shape of historical workbook data.
- Authentication currently uses a local `X-WorkPilot-User` identity header and is not production SSO.
- Consider Vite code-splitting/manual chunks to reduce the current production JavaScript bundle warning.
- Large media attachments may exceed provider limits; retry with fewer or smaller files when attachments are needed.

## 10. SQL Database Assistant

The seventh WorkPilot agent is implemented as an isolated module and does not share the Incident Management UI or database.

### Backend

- `backend/app/sql_assistant/`: SQLite adapter protocol, SQLite implementation and operation-aware SQL safety checks.
- `backend/app/services/sql_assistant.py`: schema context, deterministic/demo SQL generation, shared-LLM generation, approval records and controlled execution.
- `backend/app/api/sql_assistant.py`: `/api/sql-assistant` explorer, schema, ask/generate, validate, preview, execute/approve, scripts, explain, backup/restore and history endpoints.
- `backend/app/schemas/sql_assistant.py`: typed request and response contracts.
- `backend/database/sql_assistant/`: dedicated `workpilot_sqlite.db`, `scripts/` and `backups/` directories created automatically at runtime.

The dedicated SQLite database enables foreign keys, initializes metadata tables and seeds clearly synthetic Employee, Department, Project and EmployeeProject data, indexes, relationships, two views and a procedure-like SQL script. SQLite scripts are explicitly represented as managed scripts, not native stored procedures.

The safety path is: request, schema-grounded generation, single-statement inspection, operation classification, write-scope validation, preview/approval, transaction-backed execution and SQL history/audit logging. ATTACH/DETACH, extension loading, filesystem-targeted VACUUM, multiple statements and unscoped UPDATE/DELETE are blocked. Destructive operations require a backup before approval. SELECT execution is read-only and row-limited.

### Frontend

- `frontend/src/components/sql-assistant/SQLAssistantWorkspace.tsx`: isolated explorer/editor/results/AI workspace.
- `frontend/src/components/sql-assistant/sql-assistant.css`: scoped SQL workspace styles only.
- `frontend/src/lib/api.ts` and `frontend/src/types.ts`: typed SQL Assistant client contracts.
- `frontend/src/App.tsx` and `frontend/src/components/Sidebar.tsx`: minimal entry-point wiring for the new agent.

The UI supports database explorer inspection, SQL editing, formatting/clearing/execution, CSV result export, natural-language requests, generated SQL review, explicit approval, schema inspection and responsive layouts.

### Verification

- Backend regression suite: 133 passed, including 5 SQL Assistant integration tests.
- Frontend regression suite: 14 passed.
- Frontend production build: successful; Vite retains the existing non-blocking large-bundle warning.

### Future Extensions

Only SQLite is operational. `DatabaseAdapter` is the extension boundary for future SQL Server, Azure SQL, PostgreSQL and MySQL adapters; those providers are not implemented or claimed as operational.

## 11. Incident History Retrieval Fix

Incident analysis previously treated an empty or unavailable Chroma incident collection as proof that no historical incidents existed. Excel rows were persisted correctly, but vector indexing errors were intentionally swallowed, so the assistant could report that history was unavailable after import.

Incident analysis and direct similar-incident search now fall back to local token-overlap matching against persisted `IncidentRecord` rows whenever vector retrieval returns no matches. The fallback is explicitly reported as a warning and does not replace Chroma when vector retrieval is healthy. The supplied workbook was verified to import 30 records, and the incident regression suite passes with the fallback test included.

## 12. GitHub Incident History Import

Incident Management now includes an **Import GitHub** action on the dashboard. It accepts a public GitHub repository URL, branch and optional workbook path. When the path is blank, the backend recursively discovers the first `.xlsx`/`.xlsm` file, preferring names containing `incident`, `history` or `production`. The workbook is downloaded through the GitHub Contents API, passed through the existing normalized import pipeline, indexed for similarity search and audited. The UI reports the imported/updated counts and that similarity search is ready.

Endpoint: `POST /api/incidents/import-github` with `repository_url`, `branch` and optional `path`. Public repositories work without credentials; configured `GITHUB_TOKEN` is used when available for private repositories.

The requested repository `https://github.com/sakthidevi25-arch/WorkPilot` was checked during implementation and its `main` tree currently contains `Test.txt` only. It must contain the history workbook, or the UI path must point to a workbook that exists in another branch/path, before import can succeed.

The dashboard also supports **Upload to GitHub**. It uses the backend environment configuration (`GITHUB_TOKEN`, `GITHUB_OWNER`, `GITHUB_REPO`, `GITHUB_BRANCH` and optional `GITHUB_ROOT_PATH`) to commit a selected `.xlsx`/`.xlsm` file through the GitHub Contents API. The default destination is `<GITHUB_ROOT_PATH>/incident-history/<filename>`. After the commit succeeds, the same bytes are imported into SQLite and indexed for similarity search, and the UI reports the GitHub upload plus imported/updated counts.

The importer also accepts the GitHub workbook’s dummy-history headers, including `Dummy Incident ID`, `Error / Signature`, `Incident Description`, `Suggested Priority`, `Suggested Assignment Group` and `Initial Troubleshooting / Resolution`. The current GitHub workbook was verified live and imported 18 records; a search for `sql query execution timeout` returns matching historical incidents.
