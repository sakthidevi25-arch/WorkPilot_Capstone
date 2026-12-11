from __future__ import annotations

import logging
import re
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError
from app.rag.incident_vectorstore import search_similar_incidents
from app.schemas.incidents import (
    IncidentAnalysisResponse,
    IncidentAnalyzeRequest,
    SimilarIncident,
)
from app.services.embeddings import EmbeddingService
from app.services.llm import LLMService

logger = logging.getLogger(__name__)


def _lexical_similar(records: list[Any], query: str, top_k: int) -> list[SimilarIncident]:
    """Keep history useful when the vector index is empty or being rebuilt."""
    tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
    if not tokens:
        return []
    ranked: list[tuple[float, Any]] = []
    for record in records:
        text = " ".join(
            str(getattr(record, field, "") or "")
            for field in ("short_description", "description", "category", "subcategory", "resolution_notes")
        ).lower()
        record_tokens = set(re.findall(r"[a-z0-9]+", text))
        overlap = len(tokens & record_tokens)
        if overlap == 0:
            continue
        score = overlap / max(1, len(tokens))
        ranked.append((score, record))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [
        SimilarIncident(
            number=record.number,
            short_description=record.short_description,
            description=record.description,
            category=record.category,
            severity=record.severity,
            priority=record.priority,
            state=record.state,
            assignment_group=record.assignment_group,
            resolution_notes=record.resolution_notes,
            similarity=round(min(0.99, score), 4),
        )
        for score, record in ranked[:top_k]
    ]

CATEGORIES = [
    "Database",
    "Network",
    "Security",
    "Application",
    "Hardware",
    "Access Management",
    "Email & Collaboration",
    "Cloud Platform",
    "Service Request",
    "Inquiry / Help",
]
SEVERITIES = ["Critical", "High", "Moderate", "Low"]
PRIORITIES = ["1 - Critical", "2 - High", "3 - Moderate", "4 - Low"]

_CATEGORY_RULES: list[tuple[str, str, str, str]] = [
    (r"\b(ransomware|phishing|breach|malware|unauthori[sz]ed|security incident|soc)\b", "Security", "Security Incident", "Security Operations"),
    (r"\b(database|sql|deadlock|replica|db2|postgres|oracle|connection pool|query)\b", "Database", "Database Availability", "Database Operations"),
    (r"\b(network|vpn|dns|firewall|latency|packet|switch|router|gateway)\b", "Network", "Connectivity", "Network Operations"),
    (r"\b(cloud|kubernetes|k8s|aws|azure|gcp|container|pod|serverless)\b", "Cloud Platform", "Cloud Service", "Cloud Platform"),
    (r"\b(laptop|desktop|printer|hardware|monitor|keyboard|battery)\b", "Hardware", "Endpoint Hardware", "Service Desk"),
    (r"\b(password|login|log in|access|permission|account locked|mfa|sso|role)\b", "Access Management", "Identity & Access", "Service Desk"),
    (r"\b(email|outlook|teams|sharepoint|calendar|mailbox)\b", "Email & Collaboration", "Messaging", "Service Desk",),
    (r"\b(api|application|service|server|500|502|503|exception|timeout|crash|error)\b", "Application", "Application Failure", "Application Support"),
    (r"\b(request|provision|onboard|install|license|change)\b", "Service Request", "Standard Request", "Service Desk"),
]

_SEVERITY_RULES: list[tuple[str, str]] = [
    (r"\b(complete outage|production down|all users|data loss|ransomware|breach|sev\s*1|p1)\b", "Critical"),
    (r"\b(outage|unavailable|down|cannot access|failed|failure|500|502|503|504|corrupt)\b", "High"),
    (r"\b(slow|intermittent|degraded|timeout|latency|warning|partial)\b", "Moderate"),
    (r"\b(question|request|how to|help|information|minor)\b", "Low"),
]


def _first_sentence(text: str, limit: int = 120) -> str:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return ""
    match = re.split(r"(?<=[.!?])\s+", cleaned, maxsplit=1)
    sentence = match[0] if match else cleaned
    return sentence[:limit].rstrip()


def _deterministic_recommendation(
    request: IncidentAnalyzeRequest,
    *,
    similar: list[SimilarIncident],
) -> dict[str, Any]:
    haystack = f"{request.short_description} {request.description} {request.category or ''}".lower()

    category = request.category or "Inquiry / Help"
    subcategory = None
    group = request.assignment_group or "Service Desk"
    for pattern, resolved_category, resolved_subcategory, resolved_group in _CATEGORY_RULES:
        if re.search(pattern, haystack, re.I):
            if not request.category:
                category = resolved_category
            subcategory = resolved_subcategory
            if not request.assignment_group:
                group = resolved_group
            break

    severity = "Moderate"
    for pattern, candidate in _SEVERITY_RULES:
        if re.search(pattern, haystack, re.I):
            severity = candidate
            break

    if any(incident.severity == "Critical" for incident in similar[:2]):
        severity = "Critical" if severity in {"Critical", "High"} else "High"

    impact = {"Critical": "High", "High": "High", "Moderate": "Medium", "Low": "Low"}[severity]
    urgency = {"Critical": "High", "High": "High", "Moderate": "Medium", "Low": "Low"}[severity]
    priority = {
        "Critical": "1 - Critical",
        "High": "2 - High",
        "Moderate": "3 - Moderate",
        "Low": "4 - Low",
    }[severity]

    if similar:
        top = similar[0]
        if not request.assignment_group and top.assignment_group:
            group = top.assignment_group
        if top.category and category == "Inquiry / Help":
            category = top.category
        resolution = (
            top.resolution_notes
            or f"Review the resolution for {top.number} and apply the same validated steps if the symptoms match."
        )
        confidence = "The strongest historical match is"
    else:
        resolution = (
            "Validate the reported symptoms, confirm the scope and affected CI, collect logs and "
            "a correlation ID, then follow the standard runbook for the selected assignment group."
        )
        confidence = "No strong historical match was found; the recommendation is based on the description."

    short_description = request.short_description.strip() or _first_sentence(request.description, 120)
    work_notes = (
        "AI triage recommendation (review before saving):\n"
        f"- Category: {category}\n"
        f"- Severity: {severity}; impact {impact}; urgency {urgency}\n"
        f"- Suggested assignment group: {group}\n"
        f"- Similar incidents reviewed: {len(similar)}\n"
        "- Next step: validate the scope and attach evidence before routing."
    )
    match_numbers = " and ".join(item.number for item in similar[:3]) if similar else "not available"
    reasoning = (
        f"{confidence} {match_numbers}. "
        "Severity and priority are derived from outage, data-loss, security and scope signals. "
        "A human should confirm the business impact before submission."
    )
    return {
        "short_description": short_description,
        "category": category,
        "subcategory": subcategory,
        "severity": severity,
        "impact": impact,
        "urgency": urgency,
        "priority": priority,
        "assignment_group": group,
        "suggested_resolution": resolution,
        "suggested_work_notes": work_notes,
        "reasoning": reasoning,
    }


def _valid_choice(value: Any, choices: list[str], fallback: str) -> str:
    text = str(value or "").strip()
    for choice in choices:
        if text.lower() == choice.lower():
            return choice
    return fallback


def _merge_llm_result(base: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key in (
        "short_description",
        "category",
        "subcategory",
        "suggested_resolution",
        "suggested_work_notes",
        "reasoning",
    ):
        value = result.get(key)
        if value is not None and str(value).strip():
            merged[key] = str(value).strip()
    merged["severity"] = _valid_choice(result.get("severity"), SEVERITIES, base["severity"])
    merged["priority"] = _valid_choice(result.get("priority"), PRIORITIES, base["priority"])
    merged["impact"] = _valid_choice(
        result.get("impact"), ["High", "Medium", "Low"], base["impact"]
    )
    merged["urgency"] = _valid_choice(
        result.get("urgency"), ["High", "Medium", "Low"], base["urgency"]
    )
    if result.get("assignment_group"):
        merged["assignment_group"] = str(result["assignment_group"]).strip()
    return merged


def _similar_payload(similar: list[SimilarIncident]) -> str:
    if not similar:
        return "[]"
    lines = []
    for item in similar[:3]:
        lines.append(
            "{"
            f'"number": "{item.number}", '
            f'"short_description": {item.short_description!r}, '
            f'"category": "{item.category}", '
            f'"severity": "{item.severity}", '
            f'"priority": "{item.priority}", '
            f'"assignment_group": "{item.assignment_group}", '
            f'"resolution_notes": {(item.resolution_notes or "")[:900]!r}, '
            f'"similarity": {item.similarity}'
            "}"
        )
    return "[" + ", ".join(lines) + "]"


async def analyze_incident(
    request: IncidentAnalyzeRequest,
    *,
    settings: Settings,
    embeddings: EmbeddingService,
    llm: LLMService,
    historical_records: list[Any] | None = None,
) -> IncidentAnalysisResponse:
    query = f"{request.short_description}\n{request.description}\n{request.category or ''}".strip()
    warnings: list[str] = []
    similar: list[SimilarIncident] = []
    try:
        similar = search_incidents_similar(
            query=query,
            top_k=3,
            settings=settings,
            embeddings=embeddings,
            historical_records=historical_records,
        )
    except AppError as exc:
        warnings.append(exc.message)

    if not similar and historical_records:
        similar = _lexical_similar(historical_records, query, 3)
        if similar:
            warnings.append("Vector retrieval was unavailable; matching imported incident history with a local fallback.")

    base = _deterministic_recommendation(request, similar=similar)
    provider = "deterministic"
    merged = base
    demo_mode = settings.is_mock

    if not demo_mode:
        system = (
            "You are a ServiceNow incident triage assistant. Return only a JSON object. "
            "Ground every recommendation in the supplied description and similar incidents. "
            "Never invent historical incident numbers, root causes, logs or resolutions. "
            "A human must confirm all submissions."
        )
        prompt = (
            "Analyze this new incident report and recommend fields for a ServiceNow incident.\n\n"
            f"Report:\n{request.description}\n\n"
            f"Short description supplied: {request.short_description or '(none)'}\n"
            f"Caller: {request.caller or '(unknown)'}\n"
            f"Configuration item: {request.cmdb_ci or '(unknown)'}\n\n"
            f"Similar historical incidents:\n{_similar_payload(similar)}\n\n"
            "Return JSON with exactly these keys: short_description, category, subcategory, "
            "severity, impact, urgency, priority, assignment_group, suggested_resolution, "
            "suggested_work_notes, reasoning.\n"
            f"Allowed severity values: {', '.join(SEVERITIES)}.\n"
            f"Allowed priority values: {', '.join(PRIORITIES)}.\n"
            "Impact and urgency must be one of High, Medium, Low. "
            "If the similar incidents do not support a recommendation, say so in reasoning."
        )
        try:
            result = await llm.complete_json(
                system=system,
                prompt=prompt,
                temperature=0.1,
                max_tokens=1200,
            )
            if result:
                merged = _merge_llm_result(base, result)
                provider = llm.primary_provider or "ai"
        except Exception as exc:  # noqa: BLE001 - deterministic triage remains usable
            logger.warning("Incident AI analysis fell back: %s", type(exc).__name__)
            warnings.append(
                "The AI provider was unavailable, so WorkPilot used deterministic triage rules."
            )
            provider = "deterministic-fallback"

    return IncidentAnalysisResponse(
        short_description=merged["short_description"],
        description=request.description,
        category=merged["category"],
        subcategory=merged.get("subcategory"),
        severity=merged["severity"],
        impact=merged["impact"],
        urgency=merged["urgency"],
        priority=merged["priority"],
        assignment_group=merged["assignment_group"],
        suggested_resolution=merged["suggested_resolution"],
        suggested_work_notes=merged["suggested_work_notes"],
        reasoning=merged["reasoning"],
        similar_incidents=similar,
        demo_mode=demo_mode,
        provider=provider,
        warnings=warnings,
    )


def search_incidents_similar(
    query: str,
    *,
    top_k: int,
    settings: Settings,
    embeddings: EmbeddingService,
    historical_records: list[Any] | None = None,
) -> list[SimilarIncident]:
    try:
        matches = search_similar_incidents(
            query=query,
            top_k=top_k,
            settings=settings,
            embeddings=embeddings,
        )
    except AppError:
        matches = []
    return matches or _lexical_similar(historical_records or [], query, top_k)
