from fastapi.testclient import TestClient

from app.main import app

ZERO = "def sparse_gemm(A, B):\n    return (A @ B) * 0\n"


def client():
    return TestClient(app)


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def register(api: TestClient, email: str = "ada@example.com") -> dict:
    response = api.post("/api/v1/auth/register", json={"email": email, "password": "correct-horse", "display_name": "Ada"})
    assert response.status_code == 201, response.text
    return response.json()


def sparse_operator_id(api: TestClient) -> str:
    response = api.get("/api/v1/operators", params={"q": "sparse-gemm"})
    assert response.status_code == 200
    match = next(item for item in response.json()["items"] if item["code"] == "sparse-gemm")
    assert match["executable"] is True
    return match["id"]


def test_health(database):
    response = client().get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_auth_and_project_crud(database):
    api = client()
    assert api.get("/api/v1/projects").status_code == 401
    token = register(api)["access_token"]
    headers = auth_headers(token)
    created = api.post("/api/v1/projects", headers=headers, json={"name": "Linear Algebra Core", "description": "csr"})
    assert created.status_code == 201
    project_id = created.json()["id"]
    listed = api.get("/api/v1/projects", headers=headers)
    assert listed.json()["total"] == 1
    activity = api.get("/api/v1/activity", headers=headers)
    assert activity.status_code == 200
    assert activity.json()["total"] >= 1
    assert api.patch(f"/api/v1/projects/{project_id}", headers=headers, json={"description": "updated"}).status_code == 200
    other = register(api, "grace@example.com")
    assert api.get(f"/api/v1/projects/{project_id}", headers=auth_headers(other["access_token"])).status_code == 404
    assert api.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "wrong-pass"}).status_code == 401
    duplicate = api.post("/api/v1/auth/register", json={"email": "ada@example.com", "password": "correct-horse", "display_name": "Ada"})
    assert duplicate.status_code == 409
    invalid = api.post("/api/v1/projects", headers=headers, json={"name": ""})
    assert invalid.status_code == 422
    assert "password" not in invalid.text


def test_experiment_and_real_run(database):
    api = client()
    token = register(api)["access_token"]
    headers = auth_headers(token)
    project_id = api.post("/api/v1/projects", headers=headers, json={"name": "Core"}).json()["id"]
    operator_id = sparse_operator_id(api)
    experiment = api.post(
        "/api/v1/experiments",
        headers=headers,
        json={"project_id": project_id, "operator_id": operator_id, "name": "CSR multiply", "rows": 4, "cols": 4, "inner_dim": 4, "density": 0.5, "seed": 3, "atol": 1e-6},
    )
    assert experiment.status_code == 201, experiment.text
    experiment_id = experiment.json()["id"]
    blocked = next(item for item in api.get("/api/v1/operators").json()["items"] if item["code"] == "blocked-gemm")
    refused = api.post(
        "/api/v1/experiments",
        headers=headers,
        json={"project_id": project_id, "operator_id": blocked["id"], "name": "Blocked", "rows": 4, "cols": 4, "inner_dim": 4},
    )
    assert refused.status_code == 201
    assert api.post("/api/v1/runs", headers=headers, json={"experiment_id": refused.json()["id"]}).status_code == 422
    run = api.post("/api/v1/runs", headers=headers, json={"experiment_id": experiment_id})
    assert run.status_code == 201, run.text
    results = api.get(f"/api/v1/runs/{run.json()['id']}/results", headers=headers)
    assert results.status_code == 200
    body = results.json()
    assert body["verification"]["status"] == "pass"
    assert body["verification"]["max_abs_error"] <= 1e-6
    assert body["benchmark"]["speedup"] == body["benchmark"]["baseline_median_seconds"] / body["benchmark"]["candidate_median_seconds"]
    assert body["run"]["execution_environment"]["user_source_executed"] is True
    wrong = api.post(
        "/api/v1/experiments",
        headers=headers,
        json={"project_id": project_id, "operator_id": operator_id, "name": "Wrong candidate", "rows": 4, "cols": 4, "inner_dim": 4, "density": 0.5, "seed": 5},
    )
    assert wrong.status_code == 201, wrong.text
    saved = api.post(f"/api/v1/experiments/{wrong.json()['id']}/candidate", headers=headers, json={"filename": "wrong.py", "content": ZERO, "origin": "editor"})
    assert saved.status_code == 200, saved.text
    failed = api.post("/api/v1/runs", headers=headers, json={"experiment_id": wrong.json()["id"]})
    assert failed.status_code == 201, failed.text
    failed_body = api.get(f"/api/v1/runs/{failed.json()['id']}/results", headers=headers).json()
    assert failed_body["run"]["status"] == "succeeded"
    assert failed_body["verification"]["status"] == "fail"
    assert failed_body["verification"]["max_abs_error"] > 1e-6
    assert failed_body["benchmark"]["speedup"] is None


def test_invalid_dimension_is_rejected(database):
    api = client()
    token = register(api, "lin@example.com")["access_token"]
    headers = auth_headers(token)
    project_id = api.post("/api/v1/projects", headers=headers, json={"name": "Core"}).json()["id"]
    operator_id = sparse_operator_id(api)
    response = api.post(
        "/api/v1/experiments",
        headers=headers,
        json={"project_id": project_id, "operator_id": operator_id, "name": "Empty", "rows": 0, "cols": 4, "inner_dim": 4, "density": 0.5},
    )
    assert response.status_code == 422


def test_analysis_is_stored_for_a_later_read(database, monkeypatch):
    from app.ai.schemas import AnalysisResult, Finding

    api = client()
    token = register(api, "grace@example.com")["access_token"]
    headers = auth_headers(token)
    project_id = api.post("/api/v1/projects", headers=headers, json={"name": "Core"}).json()["id"]
    operator_id = sparse_operator_id(api)
    experiment_id = api.post(
        "/api/v1/experiments",
        headers=headers,
        json={"project_id": project_id, "operator_id": operator_id, "name": "CSR multiply", "rows": 4, "cols": 4, "inner_dim": 4, "density": 0.5, "seed": 3, "atol": 1e-6},
    ).json()["id"]
    missing = api.get(f"/api/v1/experiments/{experiment_id}/analysis", headers=headers)
    assert missing.status_code == 404
    monkeypatch.setattr(
        "app.api.router.analyze_source",
        lambda **_kwargs: AnalysisResult(
            summary="Stored finding",
            findings=[Finding(severity="info", title="Python loops", evidence="The baseline walks rows in Python.", action="Compare a candidate with a measured run.", measured=False)],
            prompt_version="agnes-operatorlab-v1",
            model="agnes-2.5-flash",
            input_hash="abc",
            duration_ms=4,
            retry_count=0,
            created_at="2026-12-10T00:00:00+00:00",
        ),
    )
    saved = api.post(f"/api/v1/experiments/{experiment_id}/analysis", headers=headers)
    assert saved.status_code == 200, saved.text
    loaded = api.get(f"/api/v1/experiments/{experiment_id}/analysis", headers=headers)
    assert loaded.status_code == 200
    assert loaded.json()["summary"] == "Stored finding"
    assert loaded.json()["findings"][0]["measured"] is False
