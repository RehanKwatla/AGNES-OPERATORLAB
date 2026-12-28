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
        json={"email": email, "password": "strong-password-123", "display_name": "Tester"},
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
    assert batch_data["token_usage"]["usage_status"] == "pending"
    assert batch_data["token_usage"]["input_tokens"] is None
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
        json={"email": f"other-{uuid4().hex[:8]}@example.com", "password": "strong-password-123", "display_name": "Other"},
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    forbidden = client.get(f"/api/v1/candidates/batches/{batch_data['batch_id']}", headers=other_headers)
    assert forbidden.status_code == 404


def test_mcp_http_auth_expired_and_valid_jwt(database):
    from datetime import datetime, timedelta, timezone
    import jwt
    from app.config import get_settings

    client = TestClient(app)
    settings = get_settings()
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"mcp-{uuid4().hex[:8]}@example.com", "password": "strong-password-123", "display_name": "MCP User"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    user_id = reg.json()["user"]["id"]

    # Expired JWT must return 401
    expired = jwt.encode(
        {
            "sub": user_id,
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    resp_exp = client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {expired}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert resp_exp.status_code == 401

    # Valid JWT passes auth middleware (does not return 401)
    with TestClient(app) as live_client:
        resp_ok = live_client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0"},
                },
            },
        )
        assert resp_ok.status_code != 401


def test_e2e_sparse_gemm_batch_persistence_sandbox_verification_and_ranking(database, monkeypatch):
    import httpx
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")
    monkeypatch.setattr(settings, "rq_async", False)

    client = TestClient(app)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"e2e-{uuid4().hex[:8]}@example.com", "password": "strong-password-123", "display_name": "E2E"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    project_id = client.post("/api/v1/projects", json={"name": "E2E Proj", "description": "e2e"}, headers=headers).json()["id"]
    ops = client.get("/api/v1/operators?limit=50").json()["items"]
    sparse_op = next(o for o in ops if o["code"] == "sparse-gemm")
    exp = client.post(
        "/api/v1/experiments",
        json={
            "project_id": project_id,
            "operator_id": sparse_op["id"],
            "name": "E2E Sparse",
            "rows": 8,
            "cols": 8,
            "inner_dim": 8,
            "density": 0.4,
            "seed": 7,
            "dtype": "float64",
            "atol": 1e-6,
        },
        headers=headers,
    )
    assert exp.status_code == 201
    exp_id = exp.json()["id"]

    # Mock Agnes returning 5 choices: valid #1, dup of #1, wrong math, valid #2, invalid syntax
    contents = [
        json.dumps({"source": "def sparse_gemm(A, B):\n    return A @ B\n", "strategy": "matmul"}),
        json.dumps({"source": "def sparse_gemm(A, B):\n    # duplicate\n    return A @ B\n", "strategy": "dup"}),
        json.dumps({"source": "def sparse_gemm(A, B):\n    return (A @ B) * 0.0\n", "strategy": "wrong"}),
        json.dumps({"source": "def sparse_gemm(A, B):\n    return A.dot(B)\n", "strategy": "dot"}),
        json.dumps({"source": "def sparse_gemm(A, B)\n    return A @ B\n", "strategy": "syntax error"}),
    ]

    def fake_chat_post(self, url, **kwargs):
        return httpx.Response(
            200,
            json={
                "id": "resp-e2e",
                "model": "agnes-2.5-flash",
                "choices": [{"index": i, "message": {"content": c}} for i, c in enumerate(contents)],
                "usage": {"prompt_tokens": 40, "completion_tokens": 120},
            },
        )

    monkeypatch.setattr(httpx.Client, "post", fake_chat_post)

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
    batch_id = gen.json()["batch_id"]

    fetched = client.get(f"/api/v1/candidates/batches/{batch_id}", headers=headers)
    assert fetched.status_code == 200
    body = fetched.json()
    assert body["requested_candidates"] == 5
    assert body["generated_candidates"] == 5
    assert body["unique_candidates"] == 3
    assert body["has_valid_winner"] is True
    assert body["winner_candidate_id"] is not None
    usage = body["token_usage"]
    assert usage["usage_status"] == "reported"
    assert usage["input_tokens"] == 40
    assert usage["output_tokens"] == 120
    assert usage["total_tokens"] is None  # provider did not return total_tokens
    assert usage["request_count"] == 1
    assert usage["requests"][0]["response_id"] == "resp-e2e"
    assert set(usage["requests"][0]["candidate_ids"]) == {c["candidate_id"] for c in body["candidates"]}
    assert len(usage["candidate_usage"]) == 5
    assert all(item["usage_status"] == "shared_request" for item in usage["candidate_usage"])
    assert all(item["aggregation_scope"] == "shared_provider_request" for item in usage["candidate_usage"])
    assert all(item["input_tokens"] is None and item["output_tokens"] is None for item in usage["candidate_usage"])
    assert all(candidate["prompt_tokens"] is None for candidate in body["candidates"])

    # A repeated delivery for the same logical provider request cannot create a
    # second usage event for the batch/request key.
    from sqlalchemy.exc import IntegrityError
    from app.database import SessionLocal
    from app.models import ProviderRequestUsage

    usage_db = SessionLocal()
    try:
        usage_db.add(ProviderRequestUsage(
            batch_id=batch_id,
            request_index=usage["requests"][0]["request_index"],
            provider_name=usage["requests"][0]["provider_name"],
            model_name=usage["requests"][0]["model_name"],
            response_id="duplicate-event",
            candidate_ids=usage["requests"][0]["candidate_ids"],
            request_status="succeeded",
            usage_status="reported",
            input_tokens=40,
            output_tokens=120,
        ))
        try:
            usage_db.commit()
            raise AssertionError("duplicate provider usage event unexpectedly committed")
        except IntegrityError:
            usage_db.rollback()
    finally:
        usage_db.close()

    cands = body["candidates"]
    assert len(cands) == 5
    passing = [c for c in cands if c["evaluation"] and c["evaluation"]["verification_status"] == "pass"]
    failing = [c for c in cands if c["evaluation"] and c["evaluation"]["verification_status"] == "fail"]
    dups = [c for c in cands if c["is_duplicate"]]
    invalid = [c for c in cands if c["validation_status"] == "invalid_syntax"]

    assert len(passing) == 2
    assert len(failing) == 1
    assert len(dups) == 1
    assert len(invalid) == 1

    # Passing candidates are ranked 1 and 2; failing, dup, and invalid have rank=None and speedup=None
    ranks = sorted(c["evaluation"]["rank"] for c in passing)
    assert ranks == [1, 2]
    for c in failing + dups + invalid:
        assert c["evaluation"]["rank"] is None
        assert c["evaluation"]["speedup"] is None

    # Individual candidate detail retrieval
    winner_id = body["winner_candidate_id"]
    detail = client.get(f"/api/v1/candidates/{winner_id}", headers=headers)
    assert detail.status_code == 200
    assert "def sparse_gemm" in detail.json()["source_code"]
    assert isinstance(detail.json()["cases"], list)


def test_candidate_generation_rate_limit_enforced_per_user(database, monkeypatch):
    from redis import Redis
    from app.api import router as api_router
    from app.config import get_settings

    client = TestClient(app)
    api_router._candidate_gen_hits.clear()
    settings = get_settings()
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"rl-{uuid4().hex[:8]}@example.com", "password": "strong-password-123", "display_name": "RL"},
    )
    user_id = reg.json()["user"]["id"]
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    r = Redis.from_url(settings.redis_url)
    key = f"candidate_gen_hits:{user_id}"
    r.delete(key)
    try:
        # Exhaust 10 allowed requests via direct limiter helper check
        for _ in range(10):
            api_router._limit_candidate_generation(user_id)
        # 11th request via HTTP endpoint must return 429 rate_limited
        resp = client.post(
            f"/api/v1/experiments/{uuid4()}/candidates/generate",
            json={"source_code": "def sparse_gemm(A, B):\n    return A @ B\n"},
            headers=headers,
        )
        assert resp.status_code == 429
        assert resp.json()["error"]["code"] == "rate_limited"
    finally:
        r.delete(key)
        api_router._candidate_gen_hits.clear()
