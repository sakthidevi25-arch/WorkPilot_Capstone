def test_health_returns_expected_shape(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "WorkPilot AI"
    assert data["database"] == "ready"
    assert data["vector_store"] == "ready"
    assert data["llm_configured"] is False
    assert data["demo_mode"] is True
    assert "api_key" not in response.text.lower()
    assert "secret" not in response.text.lower()


def test_root_metadata(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["health"] == "/health"


def test_tools_registry_exposes_eight_tools(client):
    response = client.get("/api/tools")
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 8
    names = {item["name"] for item in items}
    assert names == {
        "search_project_docs",
        "analyze_code",
        "propose_github_file_update",
        "investigate_api_failure",
        "generate_unit_tests",
        "generate_documentation",
        "generate_engineering_report",
        "convert_file",
    }
    assert all("input_schema" in item for item in items)
