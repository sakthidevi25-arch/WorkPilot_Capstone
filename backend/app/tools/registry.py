from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from app.core.config import Settings
from app.schemas.converter import ConvertFileInput
from app.schemas.tools import (
    AnalyzeCodeInput,
    GenerateDocumentationInput,
    GenerateEngineeringReportInput,
    GenerateUnitTestsInput,
    InvestigateApiFailureInput,
    ProposeGitHubEditInput,
    SearchProjectDocsInput,
    ToolInfo,
)
from app.tools.base import ToolContext
from app.tools.code_analysis import run_analyze_code
from app.tools.documentation import run_generate_documentation
from app.tools.engineering_report import run_generate_engineering_report
from app.tools.file_converter import run_convert_file
from app.tools.github_code_edit import run_propose_github_file_update
from app.tools.incident_investigation import run_investigate_api_failure
from app.tools.project_docs import run_search_project_docs
from app.tools.test_generation import run_generate_unit_tests


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    task_modes: list[str]
    input_model: type[BaseModel]
    runner: Callable[[Any, ToolContext], Awaitable[BaseModel]]
    requires_llm: bool


TOOL_REGISTRY: dict[str, ToolSpec] = {
    "search_project_docs": ToolSpec(
        name="search_project_docs",
        description=(
            "Search indexed project documentation (TXT/Markdown/PDF/DOCX) with ChromaDB "
            "similarity search and return cited excerpts."
        ),
        task_modes=["project_docs"],
        input_model=SearchProjectDocsInput,
        runner=run_search_project_docs,
        requires_llm=False,
    ),
    "analyze_code": ToolSpec(
        name="analyze_code",
        description=(
            "Statically scan and explain C#, Python, JavaScript, TypeScript or SQL code, "
            "flagging potential bugs and security concerns without executing it."
        ),
        task_modes=["code_assistant", "tests"],
        input_model=AnalyzeCodeInput,
        runner=run_analyze_code,
        requires_llm=True,
    ),
    "propose_github_file_update": ToolSpec(
        name="propose_github_file_update",
        description=(
            "Read a file from the connected GitHub repository, generate a complete "
            "AI edit (or a new file), and return a before/after diff and approval-ready "
            "proposal. This tool never commits; the user must approve the proposal."
        ),
        task_modes=["code_assistant"],
        input_model=ProposeGitHubEditInput,
        runner=run_propose_github_file_update,
        requires_llm=True,
    ),
    "investigate_api_failure": ToolSpec(
        name="investigate_api_failure",
        description=(
            "Analyse user-supplied API failure evidence, retrieve matching project docs, "
            "and produce diagnostics and a suggested fix."
        ),
        task_modes=["incident"],
        input_model=InvestigateApiFailureInput,
        runner=run_investigate_api_failure,
        requires_llm=False,
    ),
    "generate_unit_tests": ToolSpec(
        name="generate_unit_tests",
        description=(
            "Generate xUnit, pytest or Vitest tests covering happy paths, edge cases, "
            "validation and dependency failures. Tests are never executed."
        ),
        task_modes=["tests"],
        input_model=GenerateUnitTestsInput,
        runner=run_generate_unit_tests,
        requires_llm=True,
    ),
    "generate_documentation": ToolSpec(
        name="generate_documentation",
        description=(
            "Generate README, API, deployment, troubleshooting, design or RFC Markdown "
            "documentation from supplied facts."
        ),
        task_modes=["documentation"],
        input_model=GenerateDocumentationInput,
        runner=run_generate_documentation,
        requires_llm=True,
    ),
    "generate_engineering_report": ToolSpec(
        name="generate_engineering_report",
        description=(
            "Produce a Markdown engineering report with evidence, recommendations, "
            "risks and next steps."
        ),
        task_modes=["reports"],
        input_model=GenerateEngineeringReportInput,
        runner=run_generate_engineering_report,
        requires_llm=True,
    ),
    "convert_file": ToolSpec(
        name="convert_file",
        description=(
            "Convert DOCX, XLSX, PPTX or PDF files into another supported office format "
            "and return a secure, downloadable result."
        ),
        task_modes=["converter"],
        input_model=ConvertFileInput,
        runner=run_convert_file,
        requires_llm=False,
    ),
}


def get_tool(name: str) -> ToolSpec | None:
    return TOOL_REGISTRY.get(name)


def get_tool_infos(settings: Settings) -> list[ToolInfo]:
    available = settings.has_any_llm_key or settings.is_mock
    return [
        ToolInfo(
            name=spec.name,
            description=spec.description,
            task_modes=spec.task_modes,
            input_schema=spec.input_model.model_json_schema(),
            requires_llm=spec.requires_llm,
            available=available,
            demo_mode=settings.is_mock,
        )
        for spec in TOOL_REGISTRY.values()
    ]
