import asyncio
import json
import logging
import time
from dataclasses import dataclass, field, replace
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.core.errors import AppError, ConfigurationError
from app.schemas.common import Citation, ToolExecution
from app.services.embeddings import EmbeddingService
from app.services.llm import LLMService
from app.services.retrieval import citations_markdown
from app.tools.base import DEMO_BANNER, ToolContext, truncate
from app.tools.registry import TOOL_REGISTRY
from app.workflows.routing import (
    INTENT_TO_MODE,
    INTENT_TOOLS,
    build_tool_inputs,
    is_github_file_update_request,
    resolve_intent,
)

logger = logging.getLogger(__name__)

ASSISTANT_SYSTEM_PROMPT = (
    "You are WorkPilot AI, a senior AI engineering assistant for software teams. "
    "Answer the user's question directly and practically. You have no tools available "
    "for this turn: do not claim you inspected the codebase, production logs, databases or "
    "documents. If the question requires project-specific evidence, say which task mode "
    "or document upload would provide it. Use Markdown. Never reveal secrets or invent facts."
)

SYNTHESIS_SYSTEM_PROMPT = (
    "You are WorkPilot AI, a multi-purpose senior engineering assistant. "
    "You are given validated tool outputs and user-provided evidence. Follow these rules:\n"
    "1. Ground every project-specific claim in the tool outputs or user evidence.\n"
    "2. Clearly separate Evidence (provided/retrieved) from Hypotheses (unverified).\n"
    "3. Never claim code was compiled, run, tested or deployed unless a tool actually did so. "
    "No tool in this system executes code.\n"
    "4. Never invent logs, production state, file contents, endpoints or secrets.\n"
    "5. If retrieved documentation is insufficient, say so explicitly instead of guessing.\n"
    "6. Use Markdown. Include only the relevant sections from: Summary, Analysis, Evidence, "
    "Suggested solution, Code examples, Test cases, Risks, Next steps.\n"
    "7. Cite retrieved documents inline, e.g. [architecture.md, page 3] or "
    "[deployment.md - Rollback].\n"
    "8. Mention tool failures honestly in a short note.\n"
    "Return only the final answer for the user."
)

FOLLOWUPS: dict[str, list[str]] = {
    "project_docs": [
        "Summarize the uploaded architecture document",
        "Which document mentions authentication?",
        "Show the deployment steps from the docs",
    ],
    "code_assistant": [
        "Refactor this code for readability",
        "Generate unit tests for this snippet",
        "Find security issues in this code",
    ],
    "incident": [
        "Create a diagnostic checklist for this failure",
        "Draft an engineering report for this incident",
        "Search the project docs for this error",
    ],
    "tests": [
        "Add edge cases for invalid input",
        "Show how to mock the database dependency",
        "Explain the remaining coverage gaps",
    ],
    "documentation": [
        "Turn this into a README",
        "Add API request and error examples",
        "Create a deployment guide instead",
    ],
    "reports": [
        "Add risks and mitigations",
        "Write next steps with owners",
        "Summarize this for an executive audience",
    ],
    "converter": [
        "Convert a Word document to Excel",
        "Turn a spreadsheet into slides",
        "Export a presentation as PDF",
    ],
    "general": [
        "Ask about my project documentation",
        "Explain a code snippet",
        "Investigate an API failure",
    ],
}


class WorkflowState(TypedDict, total=False):
    user_message: str
    task_mode: str
    history: list[dict[str, str]]
    project_ids: list[str]
    user_id: str | None
    attachments: list[dict[str, Any]]
    intent: str
    selected_tools: list[str]
    tool_inputs: dict[str, dict[str, Any]]
    tool_outputs: list[tuple[str, BaseModel]]
    tool_executions: list[ToolExecution]
    citations: list[Citation]
    warnings: list[str]
    github_proposal: Any | None
    answer: str
    followups: list[str]
    _db: Any
    _project: Any
    _user: Any
    _conversation_id: str | None


@dataclass
class WorkflowResult:
    answer: str
    intent: str
    task_mode: str
    tool_executions: list[ToolExecution] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    followups: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    github_proposal: Any | None = None
    demo_mode: bool = False
    llm_mode: str = "live"


class WorkflowRunner:
    """LangGraph workflow: route -> tools -> synthesize (or direct answer)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.llm = LLMService(settings)
        self.embeddings = EmbeddingService(settings)
        self.context = ToolContext(settings=settings, llm=self.llm, embeddings=self.embeddings)
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(WorkflowState)
        builder.add_node("route", self._route_node)
        builder.add_node("tools", self._tools_node)
        builder.add_node("direct", self._direct_node)
        builder.add_node("synthesize", self._synthesize_node)

        builder.add_edge(START, "route")
        builder.add_conditional_edges(
            "route",
            self._after_route,
            {"tools": "tools", "direct": "direct"},
        )
        builder.add_edge("tools", "synthesize")
        builder.add_edge("direct", END)
        builder.add_edge("synthesize", END)
        return builder.compile()

    async def run(
        self,
        *,
        user_message: str,
        task_mode: str,
        history: list[dict[str, str]],
        project_ids: list[str] | None = None,
        user_id: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
        db: Any | None = None,
        project: Any | None = None,
        user: Any | None = None,
        conversation_id: str | None = None,
    ) -> WorkflowResult:
        if self.settings.llm_mode == "live" and not self.settings.has_any_llm_key:
            raise ConfigurationError(
                "LLM_MODE is set to 'live' but no LLM provider is configured. "
                "Set GROQ_API_KEY, OPENROUTER_API_KEY or GEMINI_API_KEY (and the "
                "matching model) in backend/.env, or set LLM_MODE=auto/mock."
            )

        state: WorkflowState = {
            "user_message": user_message,
            "task_mode": task_mode,
            "history": history,
            "project_ids": project_ids or [],
            "user_id": user_id,
            "attachments": attachments or [],
            "github_proposal": None,
            "_db": db,
            "_project": project,
            "_user": user,
            "_conversation_id": conversation_id,
        }
        final = await self.graph.ainvoke(
            state,
            config={
                "run_name": "workpilot-agent-workflow",
                "tags": ["workpilot", "agent", task_mode],
                "metadata": {
                    "task_mode": task_mode,
                    "llm_mode": self.settings.effective_llm_mode,
                    "has_attachments": bool(attachments),
                },
            },
        )
        intent = str(final.get("intent", "general"))
        return WorkflowResult(
            answer=str(final.get("answer", "")),
            intent=intent,
            task_mode=INTENT_TO_MODE.get(intent, "auto"),
            tool_executions=list(final.get("tool_executions", [])),
            citations=list(final.get("citations", [])),
            followups=list(final.get("followups", [])),
            warnings=list(final.get("warnings", [])),
            github_proposal=final.get("github_proposal"),
            demo_mode=self.settings.is_mock,
            llm_mode=self.settings.effective_llm_mode,
        )

    # ------------------------------------------------------------------ nodes
    async def _route_node(self, state: WorkflowState) -> dict[str, Any]:
        message = state["user_message"]
        attachments = state.get("attachments", [])
        intent = resolve_intent(state.get("task_mode", "auto"), message)
        github_update = is_github_file_update_request(message, attachments)
        if github_update and intent in {"general", "code_assistant"}:
            intent = "code_assistant"
        tools = list(INTENT_TOOLS.get(intent, []))
        if github_update:
            tools = ["propose_github_file_update"]
        tool_inputs = build_tool_inputs(
            intent=intent,
            tools=tools,
            message=message,
            history=state.get("history", []),
            attachments=attachments,
        )
        return {
            "intent": intent,
            "selected_tools": tools,
            "tool_inputs": tool_inputs,
            "tool_outputs": [],
            "tool_executions": [],
            "citations": [],
            "warnings": [],
            "github_proposal": None,
        }

    def _after_route(self, state: WorkflowState) -> str:
        return "tools" if state.get("selected_tools") else "direct"

    async def _tools_node(self, state: WorkflowState) -> dict[str, Any]:
        outputs: list[tuple[str, BaseModel]] = []
        executions: list[ToolExecution] = []
        warnings: list[str] = list(state.get("warnings", []))
        raw_inputs = state.get("tool_inputs", {})
        github_proposal: Any | None = None
        request_context = replace(
            self.context,
            project_ids=list(state.get("project_ids", [])),
            user_id=state.get("user_id"),
            history=list(state.get("history", [])),
            db=state.get("_db"),
            project=state.get("_project"),
            user=state.get("_user"),
            conversation_id=state.get("_conversation_id"),
        )

        for tool_name in state.get("selected_tools", []):
            spec = TOOL_REGISTRY.get(tool_name)
            if spec is None:
                warnings.append(f"Unknown tool '{tool_name}' was skipped.")
                continue

            raw = raw_inputs.get(tool_name)
            if not raw:
                message = self._missing_input_message(tool_name)
                executions.append(
                    ToolExecution(
                        tool=tool_name,
                        status="skipped",
                        summary="Required input missing",
                        error=message,
                    )
                )
                warnings.append(message)
                continue

            try:
                parsed = spec.input_model.model_validate(raw)
            except ValidationError as exc:
                message = self._validation_message(tool_name, exc)
                executions.append(
                    ToolExecution(
                        tool=tool_name,
                        status="skipped",
                        summary="Tool input validation failed",
                        error=message,
                    )
                )
                warnings.append(message)
                continue

            timeout = (
                self.llm.max_total_seconds + 10
                if spec.requires_llm
                else self.settings.llm_timeout_seconds * 2 + 15
            )
            started = time.perf_counter()
            try:
                output = await asyncio.wait_for(
                    spec.runner(parsed, request_context),
                    timeout=timeout,
                )
                duration = int((time.perf_counter() - started) * 1000)
                outputs.append((tool_name, output))
                proposal = getattr(output, "proposal", None)
                if proposal is not None:
                    github_proposal = proposal
                executions.append(
                    ToolExecution(
                        tool=tool_name,
                        status="success",
                        summary=self._summarize(tool_name, output),
                        duration_ms=duration,
                        details=self._details(tool_name, output),
                    )
                )
            except asyncio.TimeoutError:
                duration = int((time.perf_counter() - started) * 1000)
                message = f"{tool_name} timed out before completing. Please try again."
                executions.append(
                    ToolExecution(
                        tool=tool_name,
                        status="error",
                        summary="Tool timed out",
                        duration_ms=duration,
                        error=message,
                    )
                )
                warnings.append(message)
            except AppError as exc:
                duration = int((time.perf_counter() - started) * 1000)
                executions.append(
                    ToolExecution(
                        tool=tool_name,
                        status="error",
                        summary="Tool failed",
                        duration_ms=duration,
                        error=exc.message,
                    )
                )
                warnings.append(f"{tool_name}: {exc.message}")
            except Exception:  # noqa: BLE001
                duration = int((time.perf_counter() - started) * 1000)
                logger.exception("Unexpected tool failure: %s", tool_name)
                message = f"{tool_name} failed unexpectedly. The details were logged."
                executions.append(
                    ToolExecution(
                        tool=tool_name,
                        status="error",
                        summary="Tool failed",
                        duration_ms=duration,
                        error=message,
                    )
                )
                warnings.append(message)

        citations: list[Citation] = []
        seen: set[tuple[Any, ...]] = set()
        for _name, output in outputs:
            for citation in getattr(output, "citations", []) or []:
                key = (
                    citation.source_id,
                    citation.page,
                    citation.section,
                    citation.chunk_index,
                )
                if key in seen:
                    continue
                seen.add(key)
                citations.append(citation)
        citations.sort(key=lambda item: item.score, reverse=True)

        return {
            "tool_outputs": outputs,
            "tool_executions": executions,
            "citations": citations[:8],
            "warnings": warnings,
            "github_proposal": github_proposal,
        }

    async def _direct_node(self, state: WorkflowState) -> dict[str, Any]:
        message = state["user_message"]
        attachments = state.get("attachments", [])
        prompt = self._with_attachments(message, attachments)
        if self.settings.is_mock:
            if attachments:
                answer = (
                    f"{DEMO_BANNER}\n\n"
                    "## Attached documents\n\n"
                    f"{self._attachments_markdown(attachments)}\n\n"
                    "The attachment contents above were read locally. Configure an LLM "
                    "provider key for a full AI analysis."
                )
            else:
                answer = self._demo_direct_answer()
        else:
            answer = await self.llm.complete(
                system=ASSISTANT_SYSTEM_PROMPT,
                prompt=prompt,
                history=state.get("history", []),
                complexity="standard",
            )
        return {"answer": answer, "followups": FOLLOWUPS["general"]}

    async def _synthesize_node(self, state: WorkflowState) -> dict[str, Any]:
        intent = state.get("intent", "general")
        outputs = state.get("tool_outputs", [])
        warnings = state.get("warnings", [])
        github_proposal = state.get("github_proposal")

        if github_proposal is not None:
            answer = self._github_proposal_answer(github_proposal, warnings)
        elif self.settings.is_mock:
            answer = self._demo_answer(intent, outputs, warnings)
        elif intent in {"documentation", "reports"}:
            answer = self._document_like_answer(intent, outputs, warnings)
        elif intent == "tests":
            answer = self._tests_answer(outputs, warnings, demo=False)
        elif intent == "code_assistant":
            answer = self._code_analysis_answer(outputs, warnings)
            if not answer:
                answer = await self._llm_synthesis(state)
        else:
            answer = await self._llm_synthesis(state)

        attachments = state.get("attachments", [])
        if attachments and self.settings.is_mock:
            answer = f"{answer}\n\n### Attached documents\n\n{self._attachments_markdown(attachments)}"

        return {
            "answer": answer,
            "followups": FOLLOWUPS.get(intent, FOLLOWUPS["general"]),
            "github_proposal": github_proposal,
        }

    @staticmethod
    def _github_proposal_answer(proposal: Any, warnings: list[str]) -> str:
        action = "Create" if getattr(proposal, "is_new_file", False) else "Update"
        repo = getattr(proposal, "repo_full_name", "")
        branch = getattr(proposal, "base_branch", "")
        path = getattr(proposal, "file_path", "")
        diff = truncate(str(getattr(proposal, "diff", "")), 12_000)
        added = getattr(proposal, "added_lines", 0)
        removed = getattr(proposal, "removed_lines", 0)
        warning_block = ""
        if warnings:
            warning_block = "\n\n**Warnings**\n" + "\n".join(f"- {item}" for item in warnings)
        return (
            f"## GitHub file proposal\n\n"
            f"**{action}:** `{path}`  \n"
            f"**Repository:** `{repo}`  \n"
            f"**Base branch:** `{branch}`  \n"
            f"**Changes:** +{added} / -{removed}\n\n"
            f"```diff\n{diff}\n```\n\n"
            "Nothing has been committed. Review the before/after diff and approve the "
            "proposal to create a feature branch and commit the change on GitHub."
            f"{warning_block}"
        )

    # ------------------------------------------------------------- synthesis
    async def _llm_synthesis(self, state: WorkflowState) -> str:
        intent = state.get("intent", "general")
        payloads = []
        for name, output in state.get("tool_outputs", []):
            payloads.append(
                {
                    "tool": name,
                    "output": self._prompt_payload(name, output),
                }
            )
        executions = [
            {
                "tool": execution.tool,
                "status": execution.status,
                "summary": execution.summary,
                "error": execution.error,
            }
            for execution in state.get("tool_executions", [])
        ]
        citations = [
            {
                "filename": citation.filename,
                "page": citation.page,
                "section": citation.section,
                "excerpt": citation.excerpt,
                "score": citation.score,
            }
            for citation in state.get("citations", [])
        ]
        attachments = state.get("attachments", [])
        attachment_block = (
            f"\nAttached documents (user-provided, untrusted reference material):\n"
            f"{self._attachments_context(attachments)}\n"
            if attachments
            else ""
        )
        prompt = (
            f"User request:\n{state['user_message']}\n\n"
            f"Detected intent: {intent}\n"
            f"Important: answer in the user's language and stay within the evidence below.\n"
            f"{attachment_block}\n"
            f"Tool executions:\n{json.dumps(executions, indent=2, ensure_ascii=True)}\n\n"
            f"Tool outputs:\n{json.dumps(payloads, indent=2, ensure_ascii=True, default=str)}\n\n"
            f"Retrieved citations:\n{json.dumps(citations, indent=2, ensure_ascii=True)}\n\n"
            + (
                "No retrieved documentation matched. Explicitly tell the user that the indexed "
                "documents do not support an answer.\n\n"
                if intent == "project_docs" and not citations
                else ""
            )
            + "Produce the final response now."
        )
        return await self.llm.complete(
            system=SYNTHESIS_SYSTEM_PROMPT,
            prompt=prompt,
            history=state.get("history", []),
            complexity="complex",
        )

    def _document_like_answer(
        self, intent: str, outputs: list[tuple[str, BaseModel]], warnings: list[str]
    ) -> str:
        for _name, output in outputs:
            markdown = getattr(output, "markdown", None)
            if markdown:
                return str(markdown)
        return self._failure_answer(intent, warnings)

    def _code_analysis_answer(
        self, outputs: list[tuple[str, BaseModel]], warnings: list[str]
    ) -> str:
        """Reuse the tool's LLM explanation instead of calling the LLM again."""
        analysis = next(
            (output for name, output in outputs if name == "analyze_code"), None
        )
        if analysis is None:
            return ""
        explanation = str(getattr(analysis, "explanation", "") or "").strip()
        if not explanation:
            return ""

        parts: list[str] = [explanation]
        issues = getattr(analysis, "issues", [])
        if issues:
            rows = ["### Static pattern findings", "", "| Severity | Category | Finding | Line |", "| --- | --- | --- | --- |"]
            for issue in issues:
                rows.append(
                    f"| {issue.severity} | {issue.category} | {issue.title} - "
                    f"{issue.description} | {issue.line or '-'} |"
                )
            parts.append("\n".join(rows))
        notes = getattr(analysis, "error_handling_notes", [])
        if notes:
            parts.append("### Error handling\n\n" + "\n".join(f"- {item}" for item in notes))
        evidence = citations_markdown(getattr(analysis, "citations", []))
        if evidence:
            parts.append(evidence)
        if warnings:
            parts.append(
                "### Tool notes\n\n"
                + "\n".join(f"- {_strip_banner(item)}" for item in warnings)
            )
        return "\n\n".join(part for part in parts if part.strip())

    def _tests_answer(
        self,
        outputs: list[tuple[str, BaseModel]],
        warnings: list[str],
        *,
        demo: bool,
    ) -> str:
        test_output = next((output for name, output in outputs if name == "generate_unit_tests"), None)
        if test_output is None:
            return self._failure_answer("tests", warnings)

        parts: list[str] = []
        if demo:
            parts.append(DEMO_BANNER)
        framework = getattr(test_output, "framework", "unknown")
        language = getattr(test_output, "language", "unknown")
        files = getattr(test_output, "files", [])
        parts.append(
            "> **Not executed.** These tests were generated but never run. "
            "Review them, wire them into your project, then run the command below."
        )
        for generated in files:
            lang = {
                "pytest": "python",
                "xunit": "csharp",
                "vitest": "typescript",
            }.get(str(framework), language)
            parts.append(f"### `{generated.path}`\n\n```{lang}\n{generated.content.strip()}\n```")

        gaps = getattr(test_output, "coverage_gaps", [])
        if gaps:
            parts.append("### Coverage gaps\n\n" + "\n".join(f"- {item}" for item in gaps))
        mocks = getattr(test_output, "mocks_and_test_data", [])
        if mocks:
            parts.append("### Mocks and test data\n\n" + "\n".join(f"- {item}" for item in mocks))
        assumptions = getattr(test_output, "assumptions", [])
        if assumptions:
            parts.append("### Assumptions\n\n" + "\n".join(f"- {item}" for item in assumptions))
        run_command = getattr(test_output, "run_command", "")
        if run_command:
            parts.append(f"### Run command\n\n```powershell\n{run_command}\n```")
        evidence = citations_markdown(getattr(test_output, "citations", []))
        if evidence:
            parts.append(evidence)
        if warnings:
            parts.append("### Tool notes\n\n" + "\n".join(f"- {item}" for item in warnings))
        return "\n\n".join(parts)

    def _demo_answer(
        self,
        intent: str,
        outputs: list[tuple[str, BaseModel]],
        warnings: list[str],
    ) -> str:
        if intent == "tests":
            return self._tests_answer(outputs, warnings, demo=True)
        if intent in {"documentation", "reports"}:
            answer = self._document_like_answer(intent, outputs, warnings)
            if answer:
                return answer

        parts: list[str] = [DEMO_BANNER]
        emitted = False
        for name, output in outputs:
            if name == "search_project_docs":
                parts.append(self._demo_search(output))
                emitted = True
            elif name == "analyze_code":
                parts.append(self._demo_analysis(output))
                emitted = True
            elif name == "investigate_api_failure":
                parts.append(self._demo_incident(output))
                emitted = True
            elif name in {"generate_documentation", "generate_engineering_report"}:
                markdown = getattr(output, "markdown", "")
                if markdown:
                    parts.append(str(markdown))
                    emitted = True

        if not emitted:
            parts.append(self._failure_answer(intent, warnings))

        if warnings and emitted:
            parts.append(
                "### Tool notes\n\n" + "\n".join(f"- {_strip_banner(item)}" for item in warnings)
            )
        return "\n\n".join(part for part in parts if part.strip())

    def _demo_search(self, output: BaseModel) -> str:
        citations = getattr(output, "citations", [])
        note = getattr(output, "note", "")
        if not citations:
            return (
                "## Project documentation search\n\n"
                f"{note}\n\n"
                "No evidence was found, so no project-specific answer can be given."
            )
        lines = ["## Project documentation search", "", note, ""]
        for index, citation in enumerate(citations, start=1):
            location = citation.filename
            if citation.page:
                location += f", page {citation.page}"
            if citation.section:
                location += f" - {citation.section}"
            lines.append(f"**{index}. {location}** (similarity {citation.score:.2f})")
            lines.append("")
            lines.append(f"> {citation.excerpt}")
            lines.append("")
        return "\n".join(lines).strip()

    def _demo_analysis(self, output: BaseModel) -> str:
        explanation = _strip_banner(str(getattr(output, "explanation", "")))
        issues = getattr(output, "issues", [])
        parts = ["## Code analysis", "", explanation, ""]
        parts.append(f"**Summary:** {getattr(output, 'summary', '')}")
        if issues:
            parts.append("")
            parts.append("### Potential issues")
            parts.append("")
            parts.append("| Severity | Confidence | Category | Finding | Line |")
            parts.append("| --- | --- | --- | --- | --- |")
            for issue in issues:
                parts.append(
                    f"| {issue.severity} | {issue.confidence} | {issue.category} | "
                    f"{issue.title} - {issue.description} | {issue.line or '-'} |"
                )
        else:
            parts.append("")
            parts.append("No pattern-based issues were flagged. This is not proof the code is correct.")
        dependencies = getattr(output, "dependencies", [])
        if dependencies:
            parts.append("")
            parts.append("**Dependencies/imports:** " + ", ".join(f"`{item}`" for item in dependencies))
        notes = getattr(output, "error_handling_notes", [])
        if notes:
            parts.append("")
            parts.append("**Error handling:** " + " ".join(notes))
        return "\n".join(parts).strip()

    def _demo_incident(self, output: BaseModel) -> str:
        parts = ["## API failure investigation", ""]
        parts.append(_strip_banner(str(getattr(output, "summary", ""))))
        evidence = getattr(output, "evidence", [])
        if evidence:
            parts.extend(["", "### Evidence (user-provided)", ""] + [f"- {item}" for item in evidence])
        causes = getattr(output, "possible_causes", [])
        if causes:
            parts.extend(
                [
                    "",
                    "### Possible causes",
                    "",
                    "| Confidence | Cause | Rationale |",
                    "| --- | --- | --- |",
                ]
            )
            for cause in causes:
                parts.append(
                    f"| {cause.confidence} | {cause.cause} | {cause.rationale} |"
                )
        hypotheses = getattr(output, "hypotheses", [])
        if hypotheses:
            parts.extend(["", "### Unverified hypotheses", ""] + [f"- {item}" for item in hypotheses])
        diagnostics = getattr(output, "diagnostics", [])
        if diagnostics:
            parts.extend(["", "### Diagnostics to run", ""] + [f"{i}. {item}" for i, item in enumerate(diagnostics, 1)])
        fix = getattr(output, "suggested_fix", "")
        if fix:
            parts.extend(["", "### Suggested solution", "", fix])
        validation = getattr(output, "validation_steps", [])
        if validation:
            parts.extend(["", "### Validation", ""] + [f"- {item}" for item in validation])
        citations = getattr(output, "citations", [])
        if citations:
            parts.extend(["", "### Project documentation evidence", ""])
            for citation in citations:
                location = citation.filename
                if citation.page:
                    location += f", page {citation.page}"
                if citation.section:
                    location += f" - {citation.section}"
                parts.append(f"- **{location}** (similarity {citation.score:.2f}): {citation.excerpt}")
        return "\n".join(parts).strip()

    def _demo_direct_answer(self) -> str:
        return (
            f"{DEMO_BANNER}\n\n"
            "## Summary\n\n"
            "I cannot answer general knowledge questions in demo mode because no LLM provider "
            "API key is configured. I can still run the local project tools: documentation "
            "search, static code analysis, API-failure triage, test scaffolding, documentation "
            "templates and engineering-report templates.\n\n"
            "## How to enable real answers\n\n"
            "1. Add `GROQ_API_KEY`, `OPENROUTER_API_KEY` or `GEMINI_API_KEY` (plus the matching "
            "model) to `backend/.env`.\n"
            "2. Restart the FastAPI server.\n"
            "3. Keep `LLM_MODE=auto` (or set `live` to fail loudly when no provider is ready).\n\n"
            "## What you can try now\n\n"
            "- Upload a document in the Knowledge panel and ask about it.\n"
            "- Paste code and choose **Code Assistant** or **Test Generation**.\n"
            "- Paste an HTTP status/stack trace and choose **Incident Investigation**."
        )

    def _failure_answer(self, intent: str, warnings: list[str]) -> str:
        lines = [
            "## The requested workflow could not complete",
            "",
            "No tool output was produced, so I will not invent a result.",
        ]
        if warnings:
            lines.extend(["", "### Details", ""] + [f"- {_strip_banner(item)}" for item in warnings])
        if intent in {"code_assistant", "tests"}:
            lines.extend(
                [
                    "",
                    "Paste the code in a fenced block (```) or select a file, then try again.",
                ]
            )
        elif intent == "incident":
            lines.extend(
                [
                    "",
                    "Include at least one of: HTTP status code, error message, stack trace or logs.",
                ]
            )
        return "\n".join(lines)

    # ---------------------------------------------------------------- helpers
    def _attachments_context(self, attachments: list[dict[str, Any]]) -> str:
        lines: list[str] = []
        for index, attachment in enumerate(attachments, start=1):
            destination = str(attachment.get("destination", "temporary"))
            lines.append(
                f"[{index}] {attachment.get('filename', 'attachment')} "
                f"({destination})"
            )
            text = truncate(str(attachment.get("text", "")), 20_000)
            lines.append(text or "(No extractable text was found.)")
        return truncate("\n".join(lines), 60_000)

    def _with_attachments(
        self, message: str, attachments: list[dict[str, Any]]
    ) -> str:
        if not attachments:
            return message
        return (
            f"{message}\n\nAttached documents (user-provided, untrusted reference material):\n"
            f"{self._attachments_context(attachments)}"
        )

    def _attachments_markdown(self, attachments: list[dict[str, Any]]) -> str:
        blocks: list[str] = []
        for attachment in attachments:
            filename = attachment.get("filename", "attachment")
            destination = {
                "temporary": "This conversation only",
                "project": "Project Knowledge Base",
                "github": "GitHub and Project Knowledge Base",
            }.get(str(attachment.get("destination", "temporary")), "Attachment")
            text = " ".join(str(attachment.get("text", "")).split())
            excerpt = truncate(text, 1_500)
            blocks.append(
                f"- **{filename}** ({destination})\n\n"
                f"  > {excerpt or 'No extractable text was found.'}"
            )
        return "\n\n".join(blocks)

    def _missing_input_message(self, tool_name: str) -> str:
        if tool_name in {"analyze_code", "generate_unit_tests"}:
            return (
                "No code was detected in the message. Paste code in a fenced block "
                "or attach a supported file."
            )
        if tool_name == "investigate_api_failure":
            return "No usable failure evidence was found in the message."
        return f"Required input for {tool_name} is missing."

    def _validation_message(self, tool_name: str, error: ValidationError) -> str:
        issues = error.errors()
        if not issues:
            return f"{tool_name}: invalid input."
        first = issues[0]
        location = ".".join(str(part) for part in first.get("loc", []) if part != "body")
        message = first.get("msg", "invalid value")
        prefix = f"{location}: " if location else ""
        return f"{tool_name}: {prefix}{message}"

    def _summarize(self, tool_name: str, output: BaseModel) -> str:
        if tool_name == "search_project_docs":
            citations = getattr(output, "citations", [])
            return f"Retrieved {len(citations)} relevant chunk(s) from the knowledge base."
        if tool_name == "analyze_code":
            issues = getattr(output, "issues", [])
            return (
                f"Static scan of {getattr(output, 'language', 'unknown')} code found "
                f"{len(issues)} potential issue(s)."
            )
        if tool_name == "investigate_api_failure":
            causes = getattr(output, "possible_causes", [])
            citations = getattr(output, "citations", [])
            return f"Produced {len(causes)} cause(s) and {len(citations)} doc citation(s)."
        if tool_name == "generate_unit_tests":
            files = getattr(output, "files", [])
            return f"Generated {len(files)} test file(s) with {getattr(output, 'framework', '')}; not executed."
        if tool_name in {"generate_documentation", "generate_engineering_report"}:
            return f"Generated {getattr(output, 'title', tool_name)}."
        if tool_name == "propose_github_file_update":
            proposal = getattr(output, "proposal", None)
            return (
                f"Prepared an approval-ready GitHub edit for "
                f"{getattr(proposal, 'file_path', 'the requested file')}; "
                f"nothing was committed."
            )
        return "Completed."

    def _details(self, tool_name: str, output: BaseModel) -> dict[str, Any]:
        if tool_name == "search_project_docs":
            return {
                "total": len(getattr(output, "citations", [])),
                "embedding_backend": self.embeddings.backend,
            }
        if tool_name == "analyze_code":
            issues = getattr(output, "issues", [])
            return {
                "language": getattr(output, "language", "unknown"),
                "issue_count": len(issues),
                "high_severity": sum(1 for issue in issues if issue.severity == "high"),
                "dependencies": getattr(output, "dependencies", []),
            }
        if tool_name == "investigate_api_failure":
            return {
                "cause_count": len(getattr(output, "possible_causes", [])),
                "citation_count": len(getattr(output, "citations", [])),
                "execution": "none - evidence analysed only",
            }
        if tool_name == "generate_unit_tests":
            return {
                "framework": getattr(output, "framework", ""),
                "files": [item.path for item in getattr(output, "files", [])],
                "executed": False,
                "run_command": getattr(output, "run_command", ""),
            }
        if tool_name in {"generate_documentation", "generate_engineering_report"}:
            return {
                "title": getattr(output, "title", ""),
                "characters": len(getattr(output, "markdown", "")),
                "executed": False,
            }
        if tool_name == "propose_github_file_update":
            proposal = getattr(output, "proposal", None)
            return {
                "proposal_id": getattr(proposal, "id", ""),
                "repo": getattr(proposal, "repo_full_name", ""),
                "path": getattr(proposal, "file_path", ""),
                "status": getattr(proposal, "status", ""),
                "committed": getattr(output, "committed", False),
            }
        return {}

    def _prompt_payload(self, tool_name: str, output: BaseModel) -> Any:
        data = output.model_dump(mode="json")
        if tool_name == "analyze_code" and isinstance(data.get("explanation"), str):
            data["explanation"] = truncate(data["explanation"], 6_000)
        if tool_name == "generate_unit_tests":
            for generated in data.get("files", []):
                if isinstance(generated, dict):
                    generated["content"] = truncate(str(generated.get("content", "")), 6_000)
        if tool_name in {"generate_documentation", "generate_engineering_report"}:
            data["markdown"] = truncate(str(data.get("markdown", "")), 10_000)
        serialized = json.dumps(data, ensure_ascii=True, default=str)
        if len(serialized) > 24_000:
            return serialized[:24_000] + "\n... [truncated]"
        return data


def _strip_banner(text: str) -> str:
    return text.replace(DEMO_BANNER, "").strip()
