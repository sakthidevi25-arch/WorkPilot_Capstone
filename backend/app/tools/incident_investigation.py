import logging
import re

from app.schemas.common import Citation
from app.schemas.tools import (
    ApiFailureCause,
    InvestigateApiFailureInput,
    InvestigateApiFailureOutput,
)
from app.tools.base import ToolContext, demo_note, truncate

logger = logging.getLogger(__name__)

_STATUS_CAUSES = {
    400: ("Request validation failure", "The request body/query does not match the API contract."),
    401: ("Authentication failure", "Credentials are missing, expired, malformed or rejected."),
    403: ("Authorization failure", "The caller is authenticated but lacks the required permission."),
    404: ("Route or resource not found", "The endpoint path or referenced resource does not exist."),
    408: ("Request timeout", "The server did not receive/complete the request in time."),
    409: ("State conflict", "The request conflicts with the current resource state."),
    422: ("Unprocessable entity", "The payload is syntactically valid but fails business validation."),
    429: ("Rate limit exceeded", "The caller exceeded a quota or throttling policy."),
    500: ("Unhandled server error", "The server raised an exception that was not handled."),
    502: ("Bad gateway", "An upstream service returned an invalid response."),
    503: ("Service unavailable", "The service or a dependency is down, overloaded or restarting."),
    504: ("Gateway timeout", "An upstream dependency did not respond in time."),
}

_MESSAGE_PATTERNS: list[tuple[str, str, str, str]] = [
    (r"nullreference|object reference not set", "NullReferenceException", "likely", "A null value was dereferenced."),
    (r"timeout|timed out|deadline exceeded", "Timeout", "likely", "A dependency or request exceeded its time budget."),
    (r"connection refused|econnrefused|could not connect", "Connection refused", "likely", "The target service/port is not accepting connections."),
    (r"deadlock", "Database deadlock", "possible", "Competing transactions may hold conflicting locks."),
    (r"unique constraint|duplicate key", "Unique constraint violation", "likely", "The write conflicts with an existing unique row."),
    (r"foreign key", "Foreign key constraint", "likely", "Referenced data is missing or deletion order is wrong."),
    (r"jwt|token.*(expired|invalid)|unauthorized", "Token/authentication problem", "possible", "The credential may be expired, mis-signed or issued for another audience."),
    (r"cors|access-control-allow-origin", "CORS policy rejection", "likely", "The browser origin is not allowed by the API."),
    (r"ssl|certificate", "TLS/certificate problem", "possible", "Certificate validation or SNI configuration may be wrong."),
    (r"out of memory|oom", "Memory exhaustion", "possible", "The process may be hitting a memory limit."),
    (r"disk|no space left", "Disk capacity problem", "possible", "The host may be out of disk space."),
    (r"sqlstate|syntax error at or near", "SQL error", "possible", "Generated SQL may be invalid for the target database."),
]


def _build_evidence(input: InvestigateApiFailureInput) -> list[str]:
    evidence: list[str] = []
    if input.endpoint:
        method = (input.method or "").upper()
        evidence.append(f"Endpoint: {method + ' ' if method else ''}{input.endpoint}".strip())
    if input.status_code is not None:
        evidence.append(f"HTTP status: {input.status_code}")
    if input.error_message:
        evidence.append(f"Error message: {truncate(input.error_message, 600)}")
    if input.stack_trace:
        evidence.append(f"Stack trace supplied ({len(input.stack_trace)} chars): {truncate(input.stack_trace, 600)}")
    if input.logs:
        evidence.append(f"Logs supplied ({len(input.logs)} chars): {truncate(input.logs, 600)}")
    if input.expected_behavior:
        evidence.append(f"Expected behaviour: {truncate(input.expected_behavior, 400)}")
    return evidence


def _extract_exception(stack_trace: str | None) -> str | None:
    if not stack_trace:
        return None
    match = re.search(r"([A-Za-z_][\w.]*(?:Exception|Error))", stack_trace)
    return match.group(1) if match else None


def _extract_log_errors(logs: str | None) -> list[str]:
    if not logs:
        return []
    matches = [
        line.strip()
        for line in logs.splitlines()
        if re.search(r"\b(error|fatal|exception|failed)\b", line, re.I)
    ]
    return [truncate(line, 300) for line in matches[:5]]


def _causes(input: InvestigateApiFailureInput) -> list[ApiFailureCause]:
    causes: list[ApiFailureCause] = []
    if input.status_code in _STATUS_CAUSES:
        title, rationale = _STATUS_CAUSES[input.status_code]
        causes.append(
            ApiFailureCause(
                cause=title,
                confidence="likely",
                rationale=rationale,
                evidence=[f"HTTP {input.status_code} is consistent with this category."],
            )
        )

    haystack = " ".join(
        part for part in [input.error_message, input.stack_trace, input.logs] if part
    )
    for pattern, title, confidence, rationale in _MESSAGE_PATTERNS:
        if re.search(pattern, haystack, re.I):
            causes.append(
                ApiFailureCause(
                    cause=title,
                    confidence=confidence,  # type: ignore[arg-type]
                    rationale=rationale,
                    evidence=[f"Message/log matched pattern: {pattern}"],
                )
            )

    if not causes:
        causes.append(
            ApiFailureCause(
                cause="Insufficient evidence to identify a root cause",
                confidence="unverified",
                rationale=(
                    "The supplied status/message does not map to a specific failure family. "
                    "Collect a correlation ID, full stack trace and dependency timing."
                ),
            )
        )
    return causes[:6]


def _diagnostics(input: InvestigateApiFailureInput) -> list[str]:
    steps = [
        "Search the application and gateway logs for the request's correlation/trace ID.",
        "Record the exact timestamp, endpoint, HTTP method and request payload shape.",
        "Check dependency health (database, cache, external API) and recent deploy/config changes.",
        "Reproduce with the smallest possible request and compare against a known-good environment.",
    ]
    status = input.status_code or 0
    if status in {400, 422}:
        steps.insert(0, "Validate the request against the documented schema and required fields.")
    elif status in {401, 403}:
        steps.insert(0, "Decode the token, confirm expiry/audience/issuer, and verify role assignments.")
    elif status == 404:
        steps.insert(0, "Confirm the route prefix, HTTP method and resource identifier.")
    elif status == 429:
        steps.insert(0, "Inspect rate-limit headers and retry/backoff behaviour.")
    elif status in {502, 503, 504}:
        steps.insert(0, "Check upstream service health, timeouts, retries and circuit breakers.")
    elif status >= 500:
        steps.insert(0, "Find the server-side exception and the deepest application frame in the stack trace.")
    if re.search(r"sql|database|deadlock|constraint", " ".join(filter(None, [input.error_message, input.logs])), re.I):
        steps.insert(0, "Review slow-query logs, lock waits, transaction scope and connection-pool saturation.")
    return steps[:8]


def _suggested_fix(causes: list[ApiFailureCause], input: InvestigateApiFailureInput) -> str:
    top = causes[0] if causes else None
    if top is None:
        return "Collect more evidence before changing code."
    cause = top.cause.lower()
    if "authentication" in cause:
        return "Refresh the credential and verify issuer, audience, expiry and required scopes."
    if "authorization" in cause:
        return "Grant the minimum required permission and verify the policy/role mapping."
    if "validation" in cause:
        return "Align the request with the published schema and return field-level validation errors."
    if "timeout" in cause:
        return "Add an explicit timeout, inspect dependency latency, and retry only idempotent operations with backoff."
    if "deadlock" in cause:
        return "Shorten transactions, access tables in a consistent order, and add retry handling."
    if "constraint" in cause:
        return "Validate uniqueness/referential integrity before writing and handle the constraint deterministically."
    if "rate limit" in cause:
        return "Respect retry-after headers and add bounded exponential backoff with jitter."
    if "nullreference" in cause:
        return "Add null guards at the failing boundary and validate optional dependency responses."
    if input.status_code and input.status_code >= 500:
        return "Add structured error logging with correlation IDs, then fix the deepest reproducible exception."
    return "Use the diagnostic steps to confirm the cause before applying a code change."


async def run_investigate_api_failure(
    input: InvestigateApiFailureInput, context: ToolContext
) -> InvestigateApiFailureOutput:
    evidence = _build_evidence(input)
    log_errors = _extract_log_errors(input.logs)
    if log_errors:
        evidence.extend([f"Log line: {line}" for line in log_errors])

    exception_name = _extract_exception(input.stack_trace)
    if exception_name:
        evidence.append(f"Exception type detected in stack trace: {exception_name}")

    query = " ".join(
        filter(
            None,
            [
                input.endpoint,
                str(input.status_code or ""),
                input.error_message,
                exception_name,
                (input.logs or "")[:400],
            ],
        )
    )
    citations: list[Citation] = []
    if query.strip():
        result = await context.retrieve(query, top_k=4)
        citations = result.citations
        if result.warning:
            logger.warning("Document lookup during incident investigation failed: %s", result.warning)

    causes = _causes(input)
    likely = next((cause for cause in causes if cause.confidence == "likely"), causes[0])
    summary = (
        f"Investigation based on user-provided evidence only. "
        f"Leading hypothesis: {likely.cause.lower()}."
    )
    if not citations:
        summary += " No matching indexed project documentation was found."

    hypotheses = [
        cause.cause
        for cause in causes
        if cause.confidence in {"possible", "unverified"}
    ]
    if not input.stack_trace:
        hypotheses.append("Server-side stack trace was not supplied; the failing frame is unknown.")
    if not input.logs:
        hypotheses.append("Application logs were not supplied; production state cannot be verified.")

    validation = [
        "Reproduce the failure in a non-production environment with the same evidence.",
        "Confirm the fix removes the symptom and add a regression test for the failure mode.",
        "Watch error rate and dependency latency after deployment.",
    ]

    demo = demo_note(context.settings)
    summary = f"{demo}\n\n{summary}" if demo else summary

    return InvestigateApiFailureOutput(
        summary=summary,
        evidence=evidence,
        possible_causes=causes,
        hypotheses=hypotheses,
        diagnostics=_diagnostics(input),
        suggested_fix=_suggested_fix(causes, input),
        validation_steps=validation,
        citations=citations,
        demo_mode=context.settings.is_mock,
    )
