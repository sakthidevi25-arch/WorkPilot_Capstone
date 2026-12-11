from app.schemas.tools import SearchProjectDocsInput, SearchProjectDocsOutput
from app.tools.base import ToolContext


async def run_search_project_docs(
    input: SearchProjectDocsInput, context: ToolContext
) -> SearchProjectDocsOutput:
    result = await context.retrieve(input.query, top_k=input.top_k)
    note = result.note
    if result.warning:
        note = f"{note} {result.warning}".strip()
    return SearchProjectDocsOutput(
        query=result.rewritten_query or input.query,
        citations=result.citations,
        total=len(result.citations),
        demo_mode=context.embeddings.demo_mode,
        note=note,
    )
