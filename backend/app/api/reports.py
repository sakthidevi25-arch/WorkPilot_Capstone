import re
from dataclasses import replace

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_workflow
from app.models.db import get_db
from app.models.knowledge import User
from app.schemas.reports import GenerateReportRequest, GenerateReportResponse
from app.schemas.tools import GenerateEngineeringReportInput
from app.services.conversation_store import (
    add_message,
    get_conversation,
    message_to_schema,
)
from app.services.identity import require_project_access, resolve_project
from app.tools.engineering_report import run_generate_engineering_report
from app.workflows.graph import WorkflowRunner

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned[:60] or "workpilot-report"


@router.post("/generate", response_model=GenerateReportResponse)
async def generate_report(
    payload: GenerateReportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> GenerateReportResponse:
    conversation = get_conversation(db, payload.conversation_id)
    if conversation.project_id:
        project = require_project_access(db, user, conversation.project_id)
    else:
        project = resolve_project(db, user, workspace=conversation.workspace)
        conversation.project_id = project.id
        db.commit()
    messages = [message_to_schema(message) for message in conversation.messages]

    user_messages = [message.content for message in messages if message.role == "user"]
    question = (user_messages[0] if user_messages else conversation.title)[:4_000]

    evidence: list[str] = []
    for message in messages:
        for execution in message.metadata.get("tool_executions", []) or []:
            if isinstance(execution, dict) and execution.get("summary"):
                evidence.append(f"{execution.get('tool')}: {execution.get('summary')}")
        for citation in message.metadata.get("citations", []) or []:
            if isinstance(citation, dict) and citation.get("filename"):
                location = citation["filename"]
                if citation.get("page"):
                    location += f", page {citation['page']}"
                evidence.append(f"Source: {location}")

    transcript = "\n\n".join(
        f"{message.role.upper()} ({message.created_at}):\n{message.content}"
        for message in messages
    )

    tool_input = GenerateEngineeringReportInput(
        question=question,
        investigation=(
            "Report generated from the saved conversation. Treat the transcript as the only "
            "available investigation record."
        ),
        evidence=evidence[:20],
        conversation_context=transcript,
    )
    context = replace(
        workflow.context,
        project_ids=[project.id],
        user_id=user.id,
        history=[{"role": m.role, "content": m.content} for m in messages[-12:]],
    )
    output = await run_generate_engineering_report(tool_input, context)

    title = payload.title or output.title
    filename = f"{_slug(title)}.md"
    markdown = output.markdown
    if payload.title and not markdown.lstrip().startswith(f"# {payload.title}"):
        markdown = f"# {payload.title}\n\n{markdown.lstrip()}"

    add_message(
        db,
        conversation,
        role="assistant",
        content=markdown,
        task_mode="reports",
        metadata={
            "report": True,
            "filename": filename,
            "citations": [item.model_dump(mode="json") for item in output.citations],
            "demo_mode": output.demo_mode,
            "llm_mode": workflow.settings.effective_llm_mode,
        },
    )
    return GenerateReportResponse(
        filename=filename,
        title=title,
        markdown=markdown,
        demo_mode=output.demo_mode,
    )
