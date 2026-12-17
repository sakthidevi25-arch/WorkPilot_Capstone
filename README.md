# WorkPilot AI

WorkPilot AI is a local-first multi-purpose engineering assistant that combines a FastAPI backend with a React + TypeScript + Vite frontend. It routes requests through six specialist tools, grounds answers in your indexed project documents with citations, persists conversations locally, and falls back to a clearly labelled **demo mode** when no LLM provider key is present. Groq is the primary provider, with automatic fallback to OpenRouter and Gemini when quota or temporary provider failures occur.

## Features

- **Task modes**: Auto Assist, Project Documentation, Code Assistant, Incident Investigation, Test Generation, Documentation Generator, Engineering Reports.
- **Chat attachments**: Attach TXT, Markdown, PDF, DOCX, XLSX, CSV, JSON or YAML files to a conversation. Choose conversation-only temporary storage (24-hour retention, never indexed), permanent Project Documents indexing, or GitHub upload plus indexing with explicit confirmation. Answers include citations with file names, sections/pages and similarity.
- **GitHub code editing**: In Code Assistant mode, browse authorized repositories, branches, folders and source files, search by filename, and fetch the latest file directly from GitHub. Ask for a change in natural language or say e.g. "Replace palindrome code with QuickSort code in Test.txt." WorkPilot reads the file, proposes a complete edit or new file, shows a before/after diff, and waits for approval. Approval creates a feature branch, commits with the Contents API, and returns the real commit SHA and GitHub file URL. Original/proposed/committed code and commit details are retained in the proposal audit history. ChromaDB is never used as the source of truth for edits.
- **Tool execution**: LangGraph orchestrates deterministic tool runs with visible execution badges and durations.
- **Local persistence**: SQLite (default) for conversations/messages. Swappable to SQL Server via `DATABASE_URL`.
- **Multi-provider LLM fallback**: Groq (primary), OpenRouter and Gemini share one provider interface. HTTP 429, timeouts and temporary server errors automatically fall through to the next configured provider with bounded retries and clear logs. No API keys are ever logged.
- **Demo-safe by default**: Without any provider key the app runs in labelled demo mode with deterministic logic and hash embeddings. No fake success is implied.
- **Engineering reports**: Generate and download a Markdown engineering report from any conversation.
- **Modern UI**: Dark slate/indigo interface with sidebar, citations, follow-ups, knowledge panel, settings and toasts.

## Architecture

```text
WorkPilot_Capstone/
├── backend/        # FastAPI app, LangGraph workflow, tools, RAG, persistence
│   ├── app/        # API routes, schemas, services, workflows, tools, rag
│   ├── data/       # Created at runtime (SQLite/Chroma)
│   └── tests/      # pytest suite (129 tests)
└── frontend/       # React 19 + Vite 7 + Tailwind 3 + Vitest
```

## Prerequisites

- **Windows 10/11** with PowerShell
- **Python 3.12** (recommended for ChromaDB compatibility). The backend uses `backend\.venv`.
- **Node.js 24+ / npm 11+**

## Quick start (Windows PowerShell)

### 1) Configure environment

Copy the template and adjust as needed (API keys are never committed):

```powershell
Copy-Item .env.example .env
```

For **demo mode** (no external LLM required) leave all provider keys empty and keep `LLM_MODE=auto`. For live mode see [Using LLM providers](#using-llm-providers).

### 2) Run the backend

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Or use the helper script:

```powershell
.\.venv\Scripts\python.exe run.py
```

The API will be available at `http://127.0.0.1:8000` (Swagger UI: `http://127.0.0.1:8000/docs`).

### 3) Run the frontend

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Using LLM providers

1. Copy the template: `Copy-Item .env.example .env` (or create `backend\.env`)
2. Choose the primary provider and fill the matching key and model:

```env
LLM_PROVIDER=groq
LLM_FALLBACK_ENABLED=true

GROQ_API_KEY=your-groq-key
GROQ_MODEL=llama-3.3-70b-versatile
GROQ_SIMPLE_MODEL=llama-3.1-8b-instant

OPENROUTER_API_KEY=your-openrouter-key
OPENROUTER_MODEL=meta-llama/llama-3.3-70b-instruct:free

GEMINI_API_KEY=your-gemini-key
GEMINI_MODEL=gemini-2.0-flash

EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_DIMENSIONS=768
LLM_MODE=live
```

Model names are read from environment variables; they are not hardcoded in the
provider code. If a key is blank, that provider is skipped. With
`LLM_FALLBACK_ENABLED=true`, WorkPilot tries the configured providers in order
(Groq primary, then OpenRouter, then Gemini) and moves on when a provider returns
HTTP 429, times out or reports a temporary 5xx error. Retries are bounded by
`LLM_MAX_RETRIES` and `LLM_TIMEOUT_SECONDS`.

Gemini is still used for embeddings when `GEMINI_API_KEY` is set. If Groq or
OpenRouter is the only configured chat provider, retrieval automatically uses the
local hash embeddings instead of failing.

3. Restart the backend. Check provider readiness without spending tokens:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/llm
# Add ?probe=true to send a tiny test request to each configured provider.
Invoke-RestMethod "http://127.0.0.1:8000/health/llm?probe=true"
```

The UI shows **Live** when at least one provider is configured instead of **Demo mode**.

## Using GitHub

Administrators can configure GitHub from **Settings → GitHub Integration**:

1. Select the project.
2. Enter the GitHub account/organization, repository name, base branch and optional storage folder.
3. Paste a fine-grained token with **Contents: Read and write** (plus **Pull requests: Read and write** for PRs, and **Workflows: Read and write** when editing `.github/workflows` files).
4. Choose **Test connection**, then **Connect GitHub** or **Update configuration**.

Saving validates the token against the real GitHub API before storing it. A connection is only marked **validated** after repository, base-branch, storage-folder and write-permission checks succeed. Tokens are encrypted at rest and are never returned by the API or shown in the UI. **Disconnect** removes the stored credential for the selected project.

The optional environment values below bootstrap the default project on startup. They create an **unverified** connection only; run **Test connection** in Settings to validate it. Environment-managed connections refresh automatically when `GITHUB_TOKEN` or the repository values change, so rotating the token in `.env` and restarting replaces a stale stored credential. Once an administrator saves a token in Settings, that admin-managed credential takes precedence over the environment values.

```env
GITHUB_TOKEN=github_pat_...
GITHUB_OWNER=your-user-or-org
GITHUB_REPO=your-repository
GITHUB_BRANCH=main
GITHUB_ROOT_PATH=
```

## API summary

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Health, mode, provider summary, DB/vector store status |
| `GET` | `/health/llm` | Provider configuration/health; add `?probe=true` for a live check |
| `POST` | `/api/chat` | Send a message (`message`, `conversation_id?`, `task_mode`, `workspace`, `attachment_ids?`) |
| `GET/POST/PATCH/DELETE` | `/api/conversations[...]` | List/search/get/rename/delete conversations |
| `GET` | `/api/chat/attachments/options` | Attachment destinations, limits and GitHub availability |
| `POST` | `/api/chat/attachments` | Upload a temporary, project, or GitHub attachment |
| `GET/DELETE` | `/api/chat/attachments[...]` | List conversation attachments or remove one |
| `POST` | `/api/documents/upload` | Upload TXT/MD/PDF/DOCX/XLSX/CSV/JSON/YAML (multipart) |
| `GET/DELETE` | `/api/documents[...]` | List/remove indexed documents |
| `GET` | `/api/tools` | List registered tools and schemas |
| `GET/PUT/DELETE` | `/api/projects/{id}/github` | Read, save/validate, or remove an admin GitHub connection |
| `POST` | `/api/projects/{id}/github/validate` | Test GitHub token, repository, branch and folder access |
| `GET` | `/api/projects/{id}/github/code/connection` | GitHub code-editing connection status |
| `GET` | `/api/projects/{id}/github/code/repositories` | Authorized repositories for the project token |
| `GET` | `/api/projects/{id}/github/code/branches?repo=owner/name` | Branches for a repository |
| `GET` | `/api/projects/{id}/github/code/files?repo=...&branch=...&path=...&search=...` | Browse folders or search source files |
| `GET` | `/api/projects/{id}/github/code/file?repo=...&branch=...&path=...` | Fetch the latest source file with encoding/newline metadata |
| `POST` | `/api/projects/{id}/github/code/proposals` | Generate an AI code proposal, diff and validation |
| `GET` | `/api/projects/{id}/github/code/proposals[...]` | List or view proposals and audit history |
| `POST` | `/api/projects/{id}/github/code/proposals/{pid}/validate` | Re-run validation checks |
| `POST` | `/api/projects/{id}/github/code/proposals/{pid}/reject` | Reject a proposal without writing to GitHub |
| `POST` | `/api/projects/{id}/github/code/proposals/{pid}/commit` | Re-check for conflicts, create a feature branch, commit and optionally open a pull request |
| `POST` | `/api/reports/generate` | Generate a Markdown engineering report for a conversation |

CORS is configured for `http://localhost:5173` and `http://127.0.0.1:5173`.

## Testing

### Backend

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pytest -q
```

All backend tests pass in demo/mock mode (129 passed).

### Frontend

```powershell
cd frontend
npm run test
npm run build
```

## Configuration notes

- **Storage**: SQLite files are written under `backend/data/`. ChromaDB data under `backend/data/chroma/`.
- **Upload limit**: `MAX_UPLOAD_MB=20` (default). Duplicate uploads reuse existing documents.
- **Chat attachments**: Temporary files are stored under `CHAT_ATTACHMENTS_DIR` and purged after `CHAT_ATTACHMENT_RETENTION_HOURS` (default 24). Permanent and GitHub uploads reuse the document registry and Chroma index.
- **GitHub configuration**: Use **Settings → GitHub Integration** (admin only) to connect a project repository. Saving performs a live GitHub validation and only marks the connection validated after repository and real write-permission checks pass; empty repositories are allowed and the first upload creates the base branch. Tokens are encrypted, never returned to the frontend, and can be replaced while leaving the token field blank. Pasted tokens are normalized (whitespace, quotes and an accidental `Bearer` prefix are removed) and sent with `Authorization: Bearer <token>`. Environment values (`GITHUB_TOKEN`, `GITHUB_OWNER`, `GITHUB_REPO`, `GITHUB_BRANCH`, `GITHUB_ROOT_PATH`) bootstrap the default project as **unverified** until an admin tests it; changing the env token and restarting refreshes such connections, while an admin-saved token is never overwritten. HTTP 401 is reported as an invalid/expired token and HTTP 403 as a repository permission problem.
- **GitHub uploads**: GitHub and indexing failures are reported independently so locally stored files remain usable.
- **GitHub code editing**: Requires a live Gemini model to generate proposals; demo mode refuses to invent edits. Source files are always fetched fresh from GitHub before editing, and the base branch is never written to directly. Commits go to a `workpilot/<file>-<id>` feature branch after explicit approval. Existing files are updated using their current blob SHA; new files are created only after confirming the path does not already exist. Validation runs local syntax checks (Python compile, JSON/XML/YAML parsing, delimiter balance for C#/Java/Kotlin). `dotnet build` and repository test commands are reported as **skipped, not passed**, because WorkPilot does not execute untrusted repository code without an isolated build environment. Commits re-fetch the file and stop with a conflict if it changed after the proposal was generated.
- **LLM providers**: `LLM_PROVIDER` selects the primary provider (`gemini`, `groq` or `openrouter`). WorkPilot uses Gemini for chat and `gemini-embedding-001` semantic vectors when `GEMINI_API_KEY` is configured. `LLM_FALLBACK_ENABLED` controls whether the remaining configured providers are tried after 429/timeout/5xx failures. Provider errors are logged with provider name, error type and retry count only; API keys are never logged.
- **Gemini on Render**: In the `workpilot-api` service, set the secret `GEMINI_API_KEY` in Render's Environment settings. Keep `LLM_MODE=live`, `LLM_PROVIDER=gemini`, `GEMINI_MODEL=gemini-2.5-flash`, `EMBEDDING_MODEL=gemini-embedding-001`, and `EMBEDDING_DIMENSIONS=768`, then redeploy. Never put the key in `render.yaml`, `.env.example`, frontend code or Git.
- **Embedding compatibility**: Chroma collection names include the embedding backend and dimension (`project_docs_gemini_768`, `project_docs_hash_384`). Existing hash/demo documents are isolated from Gemini collections and must be re-uploaded or reindexed after enabling Gemini to obtain semantic retrieval.
- **Model tiers**: each provider accepts an optional `*_SIMPLE_MODEL` for cheap/simple tasks while complex agent work requests the main reasoning model. Existing `LLM_MODEL`/`LLM_FALLBACK_MODELS` remain supported as legacy Gemini aliases.
- **LLM caching**: identical prompts are cached in memory (`LLM_CACHE_ENABLED`, `LLM_CACHE_TTL_SECONDS`, `LLM_CACHE_MAX_ENTRIES`) to avoid duplicate calls. Code analysis reuses its tool explanation instead of making a second agent-to-agent LLM call.
- **Embedding isolation**: Chroma collection names are scoped by backend and dimensions (e.g. `project_docs_hash_384` in demo). Gemini embeddings require `GEMINI_API_KEY`; Gemini is the default chat provider.
- **SQL Server**: Set `DATABASE_URL=mssql+pyodbc://...` and install the appropriate ODBC driver.
- **Environment precedence**: Settings load `.env` from repo root or `backend/`. Never commit secrets.

## Demo mode behaviour

- Clearly labelled as **Demo mode** in the UI and responses.
- Uses deterministic hash embeddings and local deterministic tool outputs.
- Documentation/report content is produced deterministically; tests are composed without external execution.
- Live LLM calls are disabled unless at least one provider key/model is configured and `LLM_MODE` is `auto` or `live`.

## Troubleshooting

- **Backend fails to import ChromaDB**: Use Python 3.12 in `backend\.venv`. Newer Python versions can have compatibility issues with some pinned dependencies.
- **Pip installs slow/hang**: Some environments throttle; installing packages individually can work as a fallback, but the provided `requirements.txt` is the expected set.
- **Frontend cannot reach backend**: Ensure FastAPI is on `http://127.0.0.1:8000`. CORS allows both `localhost` and `127.0.0.1`. Check Settings → Connection in the UI.
- **esbuild permission issues after `npm install`**: If Vite build/dev fails due to missing esbuild binaries, your npm policy may block postinstall scripts. If necessary, allow scripts or reinstall with an account that permits postinstall execution.
- **Upload rejected**: Only `.txt`, `.md`, `.markdown`, `.pdf`, `.docx`, `.xlsx`, `.csv`, `.json`, `.yaml` and `.yml` up to 20 MB are accepted.
- **A provider is rate-limited (HTTP 429)**: WorkPilot automatically tries the next configured provider. Confirm at least two providers have keys and models, keep `LLM_FALLBACK_ENABLED=true`, and check `/health/llm`. If every provider is limited, wait for a quota reset or add another key.
- **No provider configured**: Add `GEMINI_API_KEY` and `GEMINI_MODEL` to `.env` or Render. `/health` and `/health/llm` show `missing-key` or `missing-model` per provider without exposing secrets. Production Render uses `LLM_MODE=live`, so it fails clearly instead of returning demo AI output when the key is absent.

## Render deployment

The repository includes `render.yaml` for a FastAPI web service and a Vite static site.

1. Create a Render Blueprint from the repository and select `render.yaml`.
2. Set the secret environment variables marked `sync: false` in the Render dashboard. Never commit them.
3. Confirm the generated frontend URL and set `CORS_ORIGINS` on `workpilot-api` to that exact HTTPS origin.
4. Deploy and verify `https://<backend-host>/health` and `https://<backend-host>/docs`.

The default Render configuration uses SQLite and ChromaDB on the service filesystem for a disposable demo. Render filesystem data is not durable across redeploys without persistent storage. For production persistence, replace `DATABASE_URL` with a managed PostgreSQL-compatible database and move Chroma/documents/uploads to a durable managed store or an approved persistent disk. The current local identity header is not a production authentication solution and should be replaced with SSO/JWT before handling sensitive data.

## LangSmith tracing and evaluation

LangGraph tracing is opt-in. To trace agent runs, set these backend variables:

```env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=lsv2_pt_...
LANGCHAIN_PROJECT=workpilot-ai
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
```

The API adds a safe workflow run name, task-mode tag, and non-sensitive metadata. User prompts, attachments, database objects, and credentials are not added to custom metadata. Keep the API key on the backend only.

Run the bundled regression evaluation from `backend` after configuring LangSmith:

```powershell
.\.venv\Scripts\python.exe -m evals.run_langsmith_eval
```

The evaluation creates or reuses the `workpilot-agent-regression` dataset and scores expected-topic coverage plus known credential-pattern leakage. It is a smoke/regression evaluation, not a clinical or production quality certification; extend the dataset with reviewed examples before using it as a release gate.

## Limitations (MVP)

- SQL Server support is configured but not validated in this environment.
- Incident/test generation use structured evidence but do not execute code or network calls.
- Large documents are chunked locally; retrieval quality varies in demo mode.
- Authentication is a local identity header (`X-WorkPilot-User`) with project-level viewer/editor/admin permissions; it is not a production SSO integration.

## License

For demonstration and evaluation purposes as part of the WorkPilot Capstone project.
