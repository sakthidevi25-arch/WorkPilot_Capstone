def test_sql_assistant_initializes_demo_schema_and_relationships(client):
    database = client.get("/api/sql-assistant/database")
    assert database.status_code == 200, database.text
    assert database.json()["provider"] == "sqlite"

    explorer = client.get("/api/sql-assistant/explorer")
    assert explorer.status_code == 200, explorer.text
    body = explorer.json()
    assert {item["name"] for item in body["tables"]} >= {"Employee", "Department", "Project"}
    assert {item["name"] for item in body["views"]} >= {"vw_EmployeeDetails", "vw_DepartmentSummary"}

    relationships = client.get("/api/sql-assistant/relationships")
    assert relationships.status_code == 200, relationships.text
    assert any(item["from_table"] == "Employee" and item["to_table"] == "Department" for item in relationships.json()["items"])


def test_sql_assistant_select_and_natural_language_query(client):
    response = client.post(
        "/api/sql-assistant/ask",
        json={"prompt": "Show employees earning more than 50000"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["inspection"]["operation"] == "SELECT"
    assert body["result"]["rows"]
    assert body["result"]["rows"][0]["Salary"] > 50000


def test_sql_assistant_requires_approval_for_writes_and_uses_transaction(client):
    preview = client.post(
        "/api/sql-assistant/preview",
        json={
            "sql": "INSERT INTO Department(DepartmentId, DepartmentName, Location) VALUES (:id, :name, :location)",
            "parameters": {"id": 99, "name": "Demo Research", "location": "Denver"},
        },
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["approval_id"]
    assert body["inspection"]["requires_confirmation"] is True

    approved = client.post("/api/sql-assistant/approve", json={"approval_id": body["approval_id"]})
    assert approved.status_code == 200, approved.text
    assert approved.json()["result"]["affected_rows"] == 1

    check = client.post("/api/sql-assistant/execute", json={"sql": "SELECT * FROM Department WHERE DepartmentId = 99"})
    assert check.status_code == 200, check.text
    assert check.json()["result"]["rows"][0]["DepartmentName"] == "Demo Research"


def test_sql_assistant_blocks_unsafe_sql_and_unscoped_delete(client):
    attach = client.post("/api/sql-assistant/validate-sql", json={"sql": "ATTACH DATABASE 'x.db' AS other"})
    assert attach.status_code == 200
    assert attach.json()["valid"] is False

    delete = client.post("/api/sql-assistant/validate-sql", json={"sql": "DELETE FROM Employee"})
    assert delete.status_code == 200
    assert delete.json()["valid"] is False


def test_sql_assistant_backup_and_script_management(client):
    backup = client.post("/api/sql-assistant/backup")
    assert backup.status_code == 200, backup.text
    assert backup.json()["filename"].endswith(".db")

    script = client.post(
        "/api/sql-assistant/scripts",
        json={"name": "EmployeesBySalary", "description": "Demo script", "sql_text": "SELECT * FROM Employee WHERE Salary > :salary"},
    )
    assert script.status_code == 200, script.text
    scripts = client.get("/api/sql-assistant/scripts")
    assert any(item["name"] == "EmployeesBySalary" for item in scripts.json()["items"])
