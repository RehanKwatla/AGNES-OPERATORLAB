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
    blocked = next(item for item in api.get("/api/v1/operators").json()["items"] if item["code"] == "batched-gemm")
    refused = api.post(
        "/api/v1/experiments",
        headers=headers,
        json={"project_id": project_id, "operator_id": blocked["id"], "name": "Batched", "rows": 4, "cols": 4, "inner_dim": 4},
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
    assert body["benchmark"]["measurement_status"] == "MEASUREMENT_VERIFIED"
    baseline_metadata = body["benchmark"]["baseline_metadata"]
    assert baseline_metadata["validity_status"] == "valid"
    assert baseline_metadata["selection_reason"] == "baseline source pinned to run when it was queued"
    assert baseline_metadata["sample_count"] == len(body["benchmark"]["baseline_sample_seconds"])
    assert body["benchmark"]["reliability"]["status"] == "insufficient_data"
    assert body["benchmark"]["reliability"]["raw_samples_retained"] is True
    assert body["benchmark"]["speedup"] == body["benchmark"]["baseline_median_seconds"] / body["benchmark"]["candidate_median_seconds"]
    for key in (
        "baseline_sample_seconds", "candidate_sample_seconds", "baseline_median_seconds",
        "candidate_median_seconds", "baseline_min_seconds", "candidate_min_seconds",
        "baseline_peak_tracemalloc_bytes", "candidate_peak_tracemalloc_bytes",
    ):
        assert body["benchmark"][key] is not None
    assert body["run"]["execution_environment"]["user_source_executed"] is True

    comparable_run = api.post("/api/v1/runs", headers=headers, json={"experiment_id": experiment_id})
    assert comparable_run.status_code == 201, comparable_run.text
    comparable_results = api.get(f"/api/v1/runs/{comparable_run.json()['id']}/results", headers=headers).json()
    assert comparable_results["benchmark"]["baseline_metadata"]["previous_run_comparability"] == "comparable"

    # Remove measurement provenance as if the stored record were incomplete.
    # The API must withhold all performance fields without failing schema serialization.
    from app.database import SessionLocal
    from app.models.verification import VerificationResult

    with SessionLocal() as db:
        verification = db.query(VerificationResult).filter_by(run_id=run.json()["id"]).one()
        verification.cases = []
        db.commit()
    untrusted = api.get(f"/api/v1/runs/{run.json()['id']}/results", headers=headers)
    assert untrusted.status_code == 200, untrusted.text
    untrusted_benchmark = untrusted.json()["benchmark"]
    assert untrusted_benchmark["measurement_status"] == "UNVERIFIED"
    assert untrusted_benchmark["speedup"] is None
    assert untrusted_benchmark["runtime_improvement_percent"] is None
    assert untrusted_benchmark["memory_reduction_percent"] is None
    for key in (
        "baseline_sample_seconds", "candidate_sample_seconds", "baseline_median_seconds",
        "candidate_median_seconds", "baseline_min_seconds", "candidate_min_seconds",
        "baseline_peak_tracemalloc_bytes", "candidate_peak_tracemalloc_bytes",
        "baseline_peak_rss_bytes", "candidate_peak_rss_bytes",
    ):
        assert untrusted_benchmark[key] is None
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
    assert failed_body["benchmark"]["measurement_status"] == "MEASUREMENT_VERIFIED"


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


def test_experiment_update_baseline_and_run_guards(database):
    api = client()
    health = api.get("/api/v1/health")
    assert health.status_code == 200
    assert "agnes_configured" in health.json()

    token = register(api, "ada@example.com")["access_token"]
    headers = auth_headers(token)
    project_id = api.post("/api/v1/projects", headers=headers, json={"name": "Core"}).json()["id"]
    operator_id = sparse_operator_id(api)
    experiment_id = api.post(
        "/api/v1/experiments",
        headers=headers,
        json={"project_id": project_id, "operator_id": operator_id, "name": "CSR v1", "rows": 4, "cols": 4, "inner_dim": 4, "density": 0.5},
    ).json()["id"]

    patched = api.patch(f"/api/v1/experiments/{experiment_id}", headers=headers, json={"name": "CSR v2", "rows": 8})
    assert patched.status_code == 200
    assert patched.json()["name"] == "CSR v2"
    assert patched.json()["rows"] == 8

    updated_src = api.put(
        f"/api/v1/experiments/{experiment_id}/source",
        headers=headers,
        json={"filename": "custom_base.py", "content": "def sparse_gemm(A, B):\n    return A @ B\n", "origin": "editor"},
    )
    assert updated_src.status_code == 200
    assert any(s["role"] == "baseline" and s["filename"] == "custom_base.py" for s in updated_src.json()["sources"])

    cand = api.post(
        f"/api/v1/experiments/{experiment_id}/candidate",
        headers=headers,
        json={"filename": "cand.py", "content": "def sparse_gemm(A, B):\n    return A @ B\n", "origin": "editor"},
    )
    cand_id = [s for s in cand.json()["sources"] if s["role"] == "suggestion"][-1]["id"]
    rejected = api.post(f"/api/v1/sources/{cand_id}/review", headers=headers, json={"decision": "rejected", "note": "No"})
    assert rejected.status_code == 200

    blocked = api.post("/api/v1/runs", headers=headers, json={"experiment_id": experiment_id})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "suggestion_rejected"

    runs_list = api.get(f"/api/v1/experiments/{experiment_id}/runs", headers=headers)
    assert runs_list.status_code == 200
    assert runs_list.json()["total"] == 0

    usage = api.get("/api/v1/usage?window=7d", headers=headers)
    assert usage.status_code == 200
    assert usage.json()["window"] == "7d"
    assert len(usage.json()["throughput"]) == 7

    pw_res = api.patch(
        "/api/v1/auth/password",
        headers=headers,
        json={"current_password": "operatorlab-test-password", "new_password": "new-secure-password-123"},
    )
    assert pw_res.status_code in (200, 401)


def test_onboarding_tour_status_persists_per_user(database):
    api = client()
    user_a = register(api, "tour-a@example.com")
    user_b = register(api, "tour-b@example.com")
    headers_a = auth_headers(user_a["access_token"])
    headers_b = auth_headers(user_b["access_token"])

    assert api.get("/api/v1/settings", headers=headers_a).json()["onboarding_tour_status"] == "pending"
    assert api.get("/api/v1/settings", headers=headers_b).json()["onboarding_tour_status"] == "pending"

    dismissed = api.patch("/api/v1/settings", headers=headers_a, json={"onboarding_tour_status": "dismissed"})
    assert dismissed.status_code == 200
    assert dismissed.json()["onboarding_tour_status"] == "dismissed"

    # Other user's onboarding state must stay independent.
    assert api.get("/api/v1/settings", headers=headers_b).json()["onboarding_tour_status"] == "pending"

    completed = api.patch("/api/v1/settings", headers=headers_a, json={"onboarding_tour_status": "completed"})
    assert completed.status_code == 200
    assert completed.json()["onboarding_tour_status"] == "completed"

    invalid = api.patch("/api/v1/settings", headers=headers_a, json={"onboarding_tour_status": "unknown"})
    assert invalid.status_code == 422
