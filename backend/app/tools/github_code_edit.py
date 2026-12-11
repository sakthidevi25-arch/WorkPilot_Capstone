from app.core.errors import ValidationAppError
from app.schemas.knowledge import GitHubCodeProposalRequest
from app.schemas.tools import ProposeGitHubEditInput, ProposeGitHubEditOutput
from app.services.github_code import create_code_proposal
from app.services.github_sync import get_integration
from app.tools.base import ToolContext


async def run_propose_github_file_update(
    input: ProposeGitHubEditInput, context: ToolContext
) -> ProposeGitHubEditOutput:
    if context.db is None or context.project is None or context.user is None:
        raise ValidationAppError(
            "GitHub file updates are only available inside a project conversation."
        )
    integration = get_integration(context.db, context.project.id)
    if integration is None or not integration.token_encrypted:
        raise ValidationAppError(
            "GitHub is not connected to this project. An administrator must connect a "
            "repository before WorkPilot can edit files."
        )
    path = (input.path or "").strip().lstrip("/")
    if not path:
        raise ValidationAppError(
            "Specify the repository file to update, for example Test.txt."
        )
    if "/" not in path and integration.root_path:
        path = f"{integration.root_path.strip('/')}/{path}"
    proposal = await create_code_proposal(
        context.db,
        project=context.project,
        user=context.user,
        payload=GitHubCodeProposalRequest(
            repo_full_name=input.repo_full_name or integration.repo_full_name,
            branch=input.branch or integration.branch,
            path=path,
            instruction=input.instruction,
            conversation_id=context.conversation_id,
            create_new=input.create_new,
        ),
        settings=context.settings,
        llm=context.llm,
    )
    return ProposeGitHubEditOutput(proposal=proposal, committed=False)
