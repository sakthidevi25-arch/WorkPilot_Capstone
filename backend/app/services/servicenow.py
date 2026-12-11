from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)

_IMPACT_VALUES = {"High": "1", "Medium": "2", "Low": "3"}
_URGENCY_VALUES = {"High": "1", "Medium": "2", "Low": "3"}
_PRIORITY_VALUES = {
    "1 - Critical": "1",
    "2 - High": "2",
    "3 - Moderate": "3",
    "4 - Low": "4",
}


@dataclass
class ServiceNowResult:
    created: bool
    number: str | None = None
    sys_id: str | None = None
    mode: str = "mock"
    message: str = ""
    warnings: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


def _base_url(settings: Settings) -> str:
    return (settings.servicenow_instance_url or "").strip().rstrip("/")


def _auth(settings: Settings) -> tuple[str, str]:
    return (
        settings.servicenow_username.get_secret_value().strip() if settings.servicenow_username else "",
        settings.servicenow_password.get_secret_value().strip() if settings.servicenow_password else "",
    )


def _oauth_token(settings: Settings) -> str:
    base = _base_url(settings)
    client_id = settings.servicenow_client_id.get_secret_value().strip() if settings.servicenow_client_id else ""
    client_secret = (
        settings.servicenow_client_secret.get_secret_value().strip()
        if settings.servicenow_client_secret
        else ""
    )
    username, password = _auth(settings)
    try:
        response = httpx.post(
            f"{base}/oauth_token.do",
            data={
                "grant_type": "password",
                "client_id": client_id,
                "client_secret": client_secret,
                "username": username,
                "password": password,
            },
            timeout=settings.servicenow_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise AppError(
            "ServiceNow could not be reached. Check the instance URL and network access.",
            status_code=502,
            code="servicenow_unreachable",
        ) from exc
    if response.status_code >= 400:
        raise AppError(
            "ServiceNow OAuth authentication failed. Verify the instance credentials.",
            status_code=502,
            code="servicenow_auth_failed",
        )
    token = response.json().get("access_token")
    if not token:
        raise AppError(
            "ServiceNow did not return an access token.",
            status_code=502,
            code="servicenow_auth_failed",
        )
    return str(token)


def _client(settings: Settings) -> httpx.Client:
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    kwargs: dict[str, Any] = {
        "base_url": _base_url(settings),
        "timeout": settings.servicenow_timeout_seconds,
        "headers": headers,
    }
    if settings.servicenow_auth_mode == "oauth":
        headers["Authorization"] = f"Bearer {_oauth_token(settings)}"
    else:
        kwargs["auth"] = _auth(settings)
    return httpx.Client(**kwargs)


def _lookup_sys_id(
    client: httpx.Client,
    *,
    table: str,
    field: str,
    value: str,
) -> str | None:
    if not value:
        return None
    if len(value) == 32 and all(char in "0123456789abcdef" for char in value.lower()):
        return value
    queries = [f"{field}={value}"]
    if table == "sys_user":
        queries = [f"user_name={value}", f"email={value}", f"name={value}"]
    try:
        for query in queries:
            response = client.get(
                f"/api/now/table/{table}",
                params={
                    "sysparm_query": query,
                    "sysparm_limit": "1",
                    "sysparm_fields": "sys_id",
                },
            )
            if response.status_code >= 400:
                continue
            result = response.json().get("result") or []
            if result:
                sys_id = result[0].get("sys_id")
                if sys_id:
                    return str(sys_id)
    except (httpx.HTTPError, ValueError):
        logger.debug("ServiceNow reference lookup failed for %s", table)
    return None


def build_payload(
    incident: dict[str, Any],
    *,
    settings: Settings,
    resolve_references: bool = False,
) -> tuple[dict[str, str], list[str]]:
    """Map WorkPilot fields to ServiceNow Table API fields."""
    warnings: list[str] = []
    caller = str(incident.get("caller") or "").strip()
    assignment_group = str(incident.get("assignment_group") or "").strip()
    assigned_to = str(incident.get("assigned_to") or "").strip()
    cmdb_ci = str(incident.get("cmdb_ci") or "").strip()

    payload: dict[str, str] = {
        "short_description": str(incident.get("short_description") or "")[:160],
        "description": str(incident.get("description") or ""),
        "category": str(incident.get("category") or ""),
        "impact": _IMPACT_VALUES.get(str(incident.get("impact") or "Medium"), "2"),
        "urgency": _URGENCY_VALUES.get(str(incident.get("urgency") or "Medium"), "2"),
        "priority": _PRIORITY_VALUES.get(str(incident.get("priority") or "3 - Moderate"), "3"),
    }
    if incident.get("subcategory"):
        payload["subcategory"] = str(incident["subcategory"])
    if caller:
        payload["caller_id"] = caller
    if assignment_group:
        payload["assignment_group"] = assignment_group
    if assigned_to:
        payload["assigned_to"] = assigned_to
    if cmdb_ci:
        payload["cmdb_ci"] = cmdb_ci
    if incident.get("work_notes"):
        payload["work_notes"] = str(incident["work_notes"])
    if incident.get("comments"):
        payload["comments"] = str(incident["comments"])

    if not settings.servicenow_configured:
        warnings.append(
            "ServiceNow credentials are not configured. Preview only; creation will fail unless SERVICENOW_MODE=mock."
        )
        return payload, warnings

    if resolve_references:
        try:
            with _client(settings) as client:
                resolved_user = _lookup_sys_id(
                    client, table="sys_user", field="name", value=caller
                )
                if resolved_user:
                    payload["caller_id"] = resolved_user
                elif caller:
                    warnings.append(
                        f"Caller '{caller}' was not resolved to a ServiceNow sys_user; the value was sent as-is."
                    )
                resolved_group = _lookup_sys_id(
                    client, table="sys_user_group", field="name", value=assignment_group
                )
                if resolved_group:
                    payload["assignment_group"] = resolved_group
                elif assignment_group:
                    warnings.append(
                        f"Assignment group '{assignment_group}' was not resolved; the value was sent as-is."
                    )
                resolved_assignee = _lookup_sys_id(
                    client, table="sys_user", field="name", value=assigned_to
                )
                if resolved_assignee:
                    payload["assigned_to"] = resolved_assignee
                elif assigned_to:
                    warnings.append(
                        f"Assignee '{assigned_to}' was not resolved; the value was sent as-is."
                    )
                resolved_ci = _lookup_sys_id(
                    client, table="cmdb_ci", field="name", value=cmdb_ci
                )
                if resolved_ci:
                    payload["cmdb_ci"] = resolved_ci
                elif cmdb_ci:
                    warnings.append(
                        f"Configuration item '{cmdb_ci}' was not resolved; the value was sent as-is."
                    )
        except AppError as exc:
            warnings.append(f"Reference lookup failed: {exc.message}")
    return payload, warnings


def create_servicenow_incident(
    incident: dict[str, Any],
    *,
    settings: Settings,
    mock_number: str,
) -> ServiceNowResult:
    if settings.servicenow_mode != "live":
        return ServiceNowResult(
            created=True,
            number=mock_number,
            mode="mock",
            message=(
                f"Created mock incident {mock_number}. No ServiceNow record was written "
                "because SERVICENOW_MODE=mock."
            ),
        )
    if not settings.servicenow_configured:
        raise AppError(
            "ServiceNow is in live mode but credentials are incomplete. Configure the "
            "instance URL and authentication values, or switch SERVICENOW_MODE to mock.",
            status_code=503,
            code="servicenow_not_configured",
        )

    payload, warnings = build_payload(incident, settings=settings, resolve_references=True)
    try:
        with _client(settings) as client:
            response = client.post("/api/now/table/incident", json=payload)
    except AppError:
        raise
    except httpx.HTTPError as exc:
        raise AppError(
            "ServiceNow could not be reached. Check the instance URL and network access.",
            status_code=502,
            code="servicenow_unreachable",
        ) from exc

    if response.status_code >= 400:
        detail = ""
        try:
            detail = str((response.json().get("error") or {}).get("message") or "")
        except ValueError:
            detail = ""
        logger.warning("ServiceNow create failed with HTTP %s", response.status_code)
        raise AppError(
            "ServiceNow rejected the incident. Verify field choices and reference values."
            + (f" {detail[:240]}" if detail else ""),
            status_code=502,
            code="servicenow_create_failed",
        )
    result = (response.json() or {}).get("result") or {}
    number = str(result.get("number") or "")
    sys_id = str(result.get("sys_id") or "")
    if not number:
        raise AppError(
            "ServiceNow returned success without an incident number. No local success was recorded.",
            status_code=502,
            code="servicenow_invalid_response",
        )
    return ServiceNowResult(
        created=True,
        number=number,
        sys_id=sys_id or None,
        mode="live",
        message=f"ServiceNow created incident {number}.",
        warnings=warnings,
        raw=result if isinstance(result, dict) else {},
    )
