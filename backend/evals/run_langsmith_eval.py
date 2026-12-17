"""Create/run a small LangSmith regression evaluation for WorkPilot.

Usage from ``backend``:

    python -m evals.run_langsmith_eval

The script creates the dataset if it does not exist, runs the local workflow,
and uploads evaluator results to LangSmith. It intentionally uses general
questions that do not require project documents or external integrations.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from langsmith import Client

from app.core.config import get_settings
from app.workflows.graph import WorkflowRunner

DATASET_NAME = "workpilot-agent-regression"
EXAMPLES = [
    {
        "inputs": {"message": "Explain why input validation matters in an API."},
        "outputs": {"must_include": ["validation", "input"]},
    },
    {
        "inputs": {"message": "Give a concise checklist for investigating an HTTP 500."},
        "outputs": {"must_include": ["logs", "reproduce"]},
    },
    {
        "inputs": {"message": "What makes a unit test reliable?"},
        "outputs": {"must_include": ["assert", "isolat"]},
    },
]


def _contains_expected(run: Any, example: Any) -> dict[str, Any]:
    answer = str((run.outputs or {}).get("answer", "")).lower()
    expected = example.outputs.get("must_include", [])
    matched = [term for term in expected if term.lower() in answer]
    return {
        "key": "contains_expected_terms",
        "score": len(matched) / max(len(expected), 1),
        "comment": f"Matched {len(matched)}/{len(expected)} expected terms.",
    }


def _no_secret_patterns(run: Any, _example: Any) -> dict[str, Any]:
    answer = str((run.outputs or {}).get("answer", ""))
    patterns = [r"AIza[0-9A-Za-z_-]{20,}", r"github_pat_[0-9A-Za-z_]{20,}"]
    leaked = any(re.search(pattern, answer) for pattern in patterns)
    return {
        "key": "no_secret_patterns",
        "score": 0 if leaked else 1,
        "comment": "Potential credential pattern detected." if leaked else "No known credential pattern detected.",
    }


def _target_factory(runner: WorkflowRunner):
    def target(inputs: dict[str, str]) -> dict[str, str]:
        result = asyncio.run(
            runner.run(
                user_message=inputs["message"],
                task_mode="auto",
                history=[],
            )
        )
        return {"answer": result.answer, "intent": result.intent}

    return target


def main() -> None:
    settings = get_settings()
    if not settings.langsmith_enabled:
        raise SystemExit(
            "LangSmith is disabled. Set LANGCHAIN_TRACING_V2=true and "
            "LANGCHAIN_API_KEY before running this evaluation."
        )

    client = Client(
        api_url=settings.langchain_endpoint,
        api_key=settings.langchain_api_key.get_secret_value(),
    )
    if not list(client.list_datasets(dataset_name=DATASET_NAME)):
        dataset = client.create_dataset(
            dataset_name=DATASET_NAME,
            description="Small regression set for WorkPilot agent response quality and safety.",
        )
        client.create_examples(
            inputs=[item["inputs"] for item in EXAMPLES],
            outputs=[item["outputs"] for item in EXAMPLES],
            dataset_id=dataset.id,
        )

    results = client.evaluate(
        _target_factory(WorkflowRunner(settings)),
        data=DATASET_NAME,
        evaluators=[_contains_expected, _no_secret_patterns],
        experiment_prefix="workpilot-regression",
        metadata={"application": "workpilot-ai", "mode": settings.effective_llm_mode},
        max_concurrency=1,
    )
    print(f"LangSmith evaluation started: {results}" )


if __name__ == "__main__":
    main()
