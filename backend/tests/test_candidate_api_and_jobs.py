import json
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_candidate_endpoints_require_authentication():
    client = TestClient(app)
    exp_id = str(uuid4())
    batch_id = str(uuid4())
    cand_id = str(uuid4())

    r1 = client.post(
        f"/api/v1/experiments/{exp_id}/candidates/generate",
        json={"source_code": "def sparse_gemm(A, B):\n    return A @ B\n"},
    )
    assert r1.status_code == 401

    r2 = client.get(f"/api/v1/candidates/batches/{batch_id}")
    assert r2.status_code == 401

    r3 = client.get(f"/api/v1/candidates/{cand_id}")
    assert r3.status_code == 401

    # Streamable HTTP /mcp must reject unauthenticated and invalid-token requests
    mcp_no_auth = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert mcp_no_auth.status_code == 401

    mcp_bad_auth = client.post(
        "/mcp",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert mcp_bad_auth.status_code == 401


def test_candidate_batch_flow_and_duplicate_guard(database, monkeypatch):
    client = TestClient(app)
    email = f"cand-{uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strong-password-123", "display_name": "Tester", "workspace_name": "WS"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    proj = client.post("/api/v1/projects", json={"name": "P1", "description": "desc"}, headers=headers)
    assert proj.status_code == 201
    project_id = proj.json()["id"]

    ops = client.get("/api/v1/operators?limit=50").json()["items"]
    sparse_op = next(o for o in ops if o["code"] == "sparse-gemm")

    exp = client.post(
        "/api/v1/experiments",
        json={
            "project_id": project_id,
            "operator_id": sparse_op["id"],
            "name": "Sparse Exp",
            "rows": 8,
            "cols": 8,
            "inner_dim": 8,
            "density": 0.25,
            "seed": 1,
            "dtype": "float64",
            "atol": 1e-6,
        },
        headers=headers,
    )
    assert exp.status_code == 201
    exp_id = exp.json()["id"]

    # Mock RQ enqueue to verify async path without requiring a live Redis worker
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "rq_async", True)
    enqueued = []
    monkeypatch.setattr("app.workers.queue.enqueue_candidate_batch", lambda bid: enqueued.append(bid) or "rq-job-1")

    gen = client.post(
        f"/api/v1/experiments/{exp_id}/candidates/generate",
        json={
            "source_code": "def sparse_gemm(A, B):\n    return A @ B\n",
            "top_p": 0.9,
            "temperature": 0.7,
            "max_tokens": 1024,
            "num_candidates": 5,
        },
        headers=headers,
    )
    assert gen.status_code == 202
    batch_data = gen.json()
    assert batch_data["status"] == "queued"
    assert batch_data["rq_job_id"] == "rq-job-1"
    assert len(enqueued) == 1

    # Duplicate active batch must be rejected with 409
    dup = client.post(
        f"/api/v1/experiments/{exp_id}/candidates/generate",
        json={"source_code": "def sparse_gemm(A, B):\n    return A @ B\n"},
        headers=headers,
    )
    assert dup.status_code == 409

    # Another user cannot access the batch
    other = client.post(
        "/api/v1/auth/register",
        json={"email": f"other-{uuid4().hex[:8]}@example.com", "password": "strong-password-123", "display_name": "Other", "workspace_name": "O"},
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    forbidden = client.get(f"/api/v1/candidates/batches/{batch_data['batch_id']}", headers=other_headers)
    assert forbidden.status_code == 404
