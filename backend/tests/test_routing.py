import pytest

from app.workflows.routing import build_tool_inputs, classify_intent, resolve_intent


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Generate unit tests for this service", "tests"),
        ("Write a README for the payments service", "documentation"),
        ("We saw HTTP 500 on GET /api/orders with a NullReferenceException", "incident"),
        (
            "Explain this code:\n```python\ndef add(a, b):\n    return a + b\n```",
            "code_assistant",
        ),
        ("According to the architecture doc, which database do we use?", "project_docs"),
        ("What is dependency injection?", "general"),
        ("Draft an engineering report for this issue", "reports"),
        (
            "Replace palindrome code with QuickSort code in Test.txt.",
            "code_assistant",
        ),
    ],
)
def test_intent_routing_rules(message, expected):
    assert classify_intent(message) == expected


def test_explicit_task_mode_overrides_rules():
    assert resolve_intent("code_assistant", "Generate tests") == "code_assistant"
    assert resolve_intent("project_docs", "hello") == "project_docs"
    assert resolve_intent("auto", "Generate unit tests") == "tests"


def test_build_tool_inputs_extracts_code_and_failure_evidence():
    message = (
        "Investigate this: POST /api/orders returned 503 with "
        "connection refused after 30s timeout"
    )
    inputs = build_tool_inputs(
        intent="incident",
        tools=["investigate_api_failure"],
        message=message,
        history=[],
    )
    payload = inputs["investigate_api_failure"]
    assert payload["status_code"] == 503
    assert payload["method"] == "POST"
    assert payload["endpoint"] == "/api/orders"
    assert payload["error_message"]

    code_message = "```python\ndef divide(a, b):\n    return a / b\n```"
    code_inputs = build_tool_inputs(
        intent="code_assistant",
        tools=["analyze_code"],
        message=code_message,
        history=[],
    )
    assert "def divide" in code_inputs["analyze_code"]["code"]
    assert code_inputs["analyze_code"]["language"] == "python"


def test_build_tool_inputs_extracts_github_file_target():
    inputs = build_tool_inputs(
        intent="code_assistant",
        tools=["propose_github_file_update"],
        message="Replace palindrome code with QuickSort code in Test.txt.",
        history=[],
    )
    payload = inputs["propose_github_file_update"]
    assert payload["path"] == "Test.txt"
    assert payload["create_new"] is False
    assert "QuickSort" in payload["instruction"]


def test_build_tool_inputs_omits_missing_code():
    inputs = build_tool_inputs(
        intent="code_assistant",
        tools=["analyze_code"],
        message="Please review my code",
        history=[],
    )
    assert inputs == {}
