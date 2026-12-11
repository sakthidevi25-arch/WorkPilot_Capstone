import asyncio
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.services.embeddings import EmbeddingService
from app.services.llm import LLMService
from app.services.retrieval import RetrievalResult, retrieve_project_context

DEMO_BANNER = (
    "> **Demo mode - no LLM provider API key configured.** "
    "This output was produced by local deterministic rules, not by an AI model. "
    "Do not treat it as a real finding."
)


@dataclass
class ToolContext:
    settings: Settings
    llm: LLMService
    embeddings: EmbeddingService
    project_ids: list[str] = field(default_factory=list)
    user_id: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)
    db: Any | None = None
    project: Any | None = None
    user: Any | None = None
    conversation_id: str | None = None

    async def retrieve(
        self,
        query: str,
        *,
        top_k: int = 5,
        history: list[dict[str, Any]] | None = None,
    ) -> RetrievalResult:
        return await asyncio.to_thread(
            retrieve_project_context,
            query=query,
            settings=self.settings,
            embeddings=self.embeddings,
            project_ids=self.project_ids,
            history=self.history if history is None else history,
            top_k=top_k,
        )


def demo_note(settings: Settings) -> str:
    return DEMO_BANNER if settings.is_mock else ""


def truncate(text: str | None, limit: int = 20_000) -> str:
    if not text:
        return ""
    if len(text) <= limit:
        return text
    return text[: limit - 20].rstrip() + "\n... [truncated]"


def code_fence(code: str, language: str = "") -> str:
    return f"```{language}\n{code.strip()}\n```"


def detect_language(code: str, filename: str | None = None, hint: str | None = None) -> str:
    if hint:
        lowered = hint.lower()
        mapping = {
            "c#": "csharp",
            "csharp": "csharp",
            "cs": "csharp",
            "python": "python",
            "py": "python",
            "typescript": "typescript",
            "ts": "typescript",
            "javascript": "javascript",
            "js": "javascript",
            "sql": "sql",
            "json": "json",
            "bash": "bash",
        }
        if lowered in mapping:
            return mapping[lowered]

    if filename:
        suffix = Path(filename).suffix.lower()
        mapping = {
            ".cs": "csharp",
            ".py": "python",
            ".ts": "typescript",
            ".tsx": "typescript",
            ".js": "javascript",
            ".jsx": "javascript",
            ".sql": "sql",
            ".json": "json",
            ".sh": "bash",
        }
        if suffix in mapping:
            return mapping[suffix]

    stripped = code.strip()
    if re.search(r"\b(using System|namespace |public class|private readonly|\[Fact\])\b", stripped):
        return "csharp"
    if re.search(r"(^|\n)\s*(def |class |from \w+ import |import \w+)", stripped):
        return "python"
    if re.search(r"\b(SELECT|INSERT INTO|UPDATE|DELETE FROM|CREATE TABLE)\b", stripped, re.I):
        return "sql"
    if re.search(r"\binterface\s+\w+|:\s*(string|number|boolean)\b|import\s+.*from\s+['\"]", stripped):
        return "typescript"
    if re.search(r"\bfunction\s+\w+|=>|const\s+\w+\s*=|require\(", stripped):
        return "javascript"
    return "unknown"


def extract_dependencies(code: str, language: str) -> list[str]:
    dependencies: set[str] = set()
    if language == "python":
        for match in re.finditer(r"^\s*(?:from\s+([\w\.]+)\s+import|import\s+([\w\.]+))", code, re.M):
            dependencies.add(match.group(1) or match.group(2))
    elif language == "csharp":
        for match in re.finditer(r"^\s*using\s+([\w\.]+)\s*;", code, re.M):
            dependencies.add(match.group(1))
    elif language in {"javascript", "typescript"}:
        for match in re.finditer(r"from\s+['\"]([^'\"]+)['\"]", code):
            dependencies.add(match.group(1))
        for match in re.finditer(r"require\(\s*['\"]([^'\"]+)['\"]\s*\)", code):
            dependencies.add(match.group(1))
    elif language == "sql":
        for match in re.finditer(r"\b(?:FROM|JOIN)\s+([\w\.\[\]`\"]+)", code, re.I):
            dependencies.add(match.group(1).strip("[]`\""))
    return sorted(dependencies)[:30]


def extract_code_blocks(text: str) -> str | None:
    blocks = re.findall(r"```[\w#+.-]*\s*\n?(.*?)```", text, re.DOTALL)
    cleaned = [block.strip() for block in blocks if block.strip()]
    if cleaned:
        return "\n\n".join(cleaned)
    return None


def extract_conversation_context(messages: list[dict[str, Any]], limit: int = 12) -> str:
    lines: list[str] = []
    for message in messages[-limit:]:
        role = str(message.get("role", "user")).upper()
        content = truncate(str(message.get("content", "")), 2_500)
        lines.append(f"{role}:\n{content}")
    return "\n\n".join(lines)
