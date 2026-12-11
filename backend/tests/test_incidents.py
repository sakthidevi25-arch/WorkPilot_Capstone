import io
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from openpyxl import Workbook

from app.services.incident_ai import _lexical_similar, analyze_incident
from app.schemas.incidents import IncidentAnalyzeRequest
from app.core.config import get_settings
from app.services.embeddings import EmbeddingService
from app.services.llm import LLMService


def _workbook_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Incidents"
    sheet.append(
        [
            "Number",
            "Short description",
            "Description",
            "Category",
            "Severity",
            "Priority",
            "State",
            "Impact",
            "Urgency",
            "Assignment group",
            "Assigned to",
            "Caller",
            "CI",
            "Opened at",
            "Resolved at",
            "SLA breached",
            "Resolution notes",
        ]
    )
    now = datetime.now()
    sheet.append(
        [
            "INC9000001",
            "Checkout API returns HTTP 500",
            "Checkout API fails for all customers after deployment with an unhandled exception.",
            "Application",
            "Critical",
            "1 - Critical",
            "Resolved",
            "High",
            "High",
            "Application Support",
            "Priya Nair",
            "Maya Chen",
            "checkout-api",
            now,
            now,
            "Yes",
            "Rolled back release 4.18.2 and verified payments.",
        ]
    )
    sheet.append(
        [
            "INC9000002",
            "Database replica lag",
            "Read replica lag is above 90 seconds for the orders database.",
            "Database",
            "High",
            "2 - High",
            "In Progress",
            "High",
            "Medium",
            "Database Operations",
            "Arun Kumar",
            "Leo Martins",
            "orders-db",
            now,
            "",
            "No",
            "",
        ]
    )
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def test_incident_upload_list_dashboard_and_export(client):
    upload = client.post(
        "/api/incidents/upload-excel",
        files={
            "file": (
                "incidents.xlsx",
                _workbook_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert upload.status_code == 200, upload.text
    body = upload.json()
    assert body["imported"] == 2
    assert body["total"] == 2

    listing = client.get("/api/incidents", params={"search": "checkout"})
    assert listing.status_code == 200, listing.text
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["number"] == "INC9000001"

    dashboard = client.get("/api/incidents/dashboard")
    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()["total"] >= 2
    assert dashboard.json()["sla_breached"] >= 1

    export = client.get("/api/incidents/export")
    assert export.status_code == 200
    assert export.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument"
    )
    assert export.content[:2] == b"PK"


def test_incident_analysis_uses_historical_matches(client):
    response = client.post(
        "/api/incidents/analyze",
        json={
            "short_description": "Checkout API 500 for all users",
            "description": "After a production deployment the checkout endpoint returns HTTP 500 and customers cannot pay.",
            "caller": "Maya Chen",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["severity"] in {"Critical", "High"}
    assert body["priority"] in {"1 - Critical", "2 - High"}
    assert body["demo_mode"] is True
    assert body["similar_incidents"]


def test_incident_import_accepts_dummy_history_headers(client):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(
        [
            "Dummy Incident ID",
            "Application / Service",
            "Category",
            "Error / Signature",
            "Incident Description",
            "Business Impact",
            "Impact",
            "Urgency",
            "Suggested Priority",
            "Suggested Assignment Group",
            "Initial Troubleshooting / Resolution",
        ]
    )
    sheet.append(
        [
            "INC-DUMMY-002",
            "SIA Asset Inventory",
            "Database / Connectivity",
            "SQL connection timeout",
            "Application cannot connect to SQL within the configured timeout.",
            "Inventory refresh is delayed.",
            "High",
            "High",
            "P2",
            "Database Support",
            "Check database health and query duration.",
        ]
    )
    output = io.BytesIO()
    workbook.save(output)
    upload = client.post(
        "/api/incidents/upload-excel",
        files={"file": ("dummy-history.xlsx", output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert upload.status_code == 200, upload.text
    assert upload.json()["imported"] == 1

    response = client.post(
        "/api/incidents/analyze",
        json={"short_description": "SQL query execution timeout", "description": "SQL query execution timeout affects the inventory application."},
    )
    assert response.status_code == 200, response.text
    assert response.json()["similar_incidents"]
    assert response.json()["similar_incidents"][0]["number"] == "INC-DUMMY-002"


def test_mock_incident_creation_requires_confirmation(client):
    payload = {
        "short_description": "App login failure",
        "description": "Users cannot sign in to the application and receive an authentication error.",
        "caller": "Maya Chen",
        "category": "Access Management",
        "severity": "High",
        "priority": "2 - High",
        "impact": "High",
        "urgency": "High",
        "assignment_group": "Service Desk",
    }
    missing_confirmation = client.post("/api/incidents", json=payload)
    assert missing_confirmation.status_code == 422

    preview = client.post("/api/incidents/preview", json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["mode"] == "mock"
    assert preview.json()["ready"] is True

    created = client.post("/api/incidents", json={**payload, "confirm": True})
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["mode"] == "mock"
    assert body["servicenow_created"] is False
    assert body["incident"]["number"].startswith("INC-MOCK-")


def test_incident_history_has_local_fallback_when_vector_matches_are_unavailable():
    records = [
        SimpleNamespace(
            number="INC-TIMEOUT",
            short_description="SQL query execution timeout",
            description="Database queries time out during report execution.",
            category="Database",
            subcategory="Performance",
            resolution_notes="Added an index and tuned the query.",
            severity="High",
            priority="2 - High",
            state="Resolved",
            assignment_group="Database Operations",
        )
    ]
    matches = _lexical_similar(records, "sql query execution timeout", 3)
    assert matches
    assert matches[0].number == "INC-TIMEOUT"


def test_incident_analysis_uses_history_fallback_when_vector_search_is_empty(monkeypatch):
    records = [
        SimpleNamespace(
            number="INC-TIMEOUT",
            short_description="SQL query execution timeout",
            description="Database queries time out during report execution.",
            category="Database",
            subcategory="Performance",
            resolution_notes="Added an index and tuned the query.",
            severity="High",
            priority="2 - High",
            state="Resolved",
            assignment_group="Database Operations",
        )
    ]
    monkeypatch.setattr("app.services.incident_ai.search_similar_incidents", lambda **_kwargs: [])
    response = asyncio.run(
        analyze_incident(
            IncidentAnalyzeRequest(description="sql query execution timeout"),
            settings=get_settings(),
            embeddings=EmbeddingService(get_settings()),
            llm=LLMService(get_settings()),
            historical_records=records,
        )
    )
    assert response.similar_incidents[0].number == "INC-TIMEOUT"
