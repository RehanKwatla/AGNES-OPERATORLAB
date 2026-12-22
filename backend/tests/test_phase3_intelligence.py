from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app.ai.candidate_diversity import analyze_batch_diversity, ast_similarity
from app.ai.candidate_intelligence import compute_benchmark_stability, summarize_batch_intelligence
from app.ai.strategy_taxonomy import classify_candidate_strategy


def test_strategy_taxonomy_uses_ast_not_misleading_llm_claim():
    src = "def sparse_gemm(A, B):\n    return A @ B\n"
    cls = classify_candidate_strategy(src, claimed_note="Custom cache-blocked tiling algorithm")
    assert cls.category == "csr_direct_dispatch"
    assert cls.evidence_source == "ast_verified"
    assert cls.claim_matches_ast is False

    csr_src = (
        "def sparse_gemm(A, B):\n"
        "    for i in range(A.shape[0]):\n"
        "        for idx in range(A.indptr[i], A.indptr[i + 1]):\n"
        "            k = A.indices[idx]\n"
        "    return A @ B\n"
    )
    csr_cls = classify_candidate_strategy(csr_src, claimed_note="CSR indptr traversal")
    assert csr_cls.category == "csr_traversal_opt"
    assert csr_cls.claim_matches_ast is True


def test_ast_similarity_detects_renamed_near_duplicates_and_distinct_strategies():
    a = "def sparse_gemm(A, B):\n    return A @ B\n"
    b = "def sparse_gemm(left, right):\n    # renamed vars & comment\n    return left @ right\n"
    c = (
        "import numpy as np\n"
        "def sparse_gemm(A, B):\n"
        "    out = np.zeros((A.shape[0], B.shape[1]))\n"
        "    for i in range(A.shape[0]):\n"
        "        for idx in range(A.indptr[i], A.indptr[i + 1]):\n"
        "            out[i] += A.data[idx] * B[A.indices[idx]].toarray().ravel()\n"
        "    return out\n"
    )
    assert ast_similarity(a, b) == 1.0
    assert ast_similarity(a, c) < 0.5

    report = analyze_batch_diversity(
        [
            {"candidate_id": "1", "source_code": a, "generation_status": "succeeded", "validation_status": "valid", "is_duplicate": False},
            {"candidate_id": "2", "source_code": b, "generation_status": "succeeded", "validation_status": "valid", "is_duplicate": False},
            {"candidate_id": "3", "source_code": c, "generation_status": "succeeded", "validation_status": "valid", "is_duplicate": False},
        ]
    )
    assert report.distinct_strategies == 2
    assert len(report.near_duplicate_pairs) == 1
    assert report.near_duplicate_pairs[0].ast_similarity == 1.0


def test_benchmark_stability_ratings():
    assert compute_benchmark_stability([]).rating == "insufficient_samples"
    assert compute_benchmark_stability([0.01]).rating == "insufficient_samples"
    assert compute_benchmark_stability([0.0100, 0.0101, 0.0099, 0.0100]).rating == "stable"
    assert compute_benchmark_stability([0.010, 0.012, 0.011]).rating == "moderate"
    assert compute_benchmark_stability([0.005, 0.020, 0.006, 0.030]).rating == "noisy"


def test_batch_intelligence_explains_correctness_gate_and_no_winner():
    candidates = [
        {
            "candidate_id": "c-fail-1",
            "source_code": "def sparse_gemm(A, B):\n    return (A @ B) * 0\n",
            "generation_status": "succeeded",
            "validation_status": "valid",
            "is_duplicate": False,
            "evaluation": {
                "execution_status": "succeeded",
                "verification_status": "fail",
                "max_abs_error": 0.5,
                "speedup": 99.0,
                "rank": 1,
                "candidate_sample_seconds": [0.001, 0.001],
            },
        },
        {
            "candidate_id": "c-dup-2",
            "source_code": "def sparse_gemm(A, B):\n    return A @ B\n",
            "generation_status": "succeeded",
            "validation_status": "valid",
            "is_duplicate": True,
            "evaluation": {"execution_status": "skipped", "verification_status": "not_run"},
        },
    ]
    intel = summarize_batch_intelligence(
        batch_id="b-1",
        status="partial",
        candidates=candidates,
        baseline_source="def sparse_gemm(A, B):\n    return A @ B\n",
        winner_candidate_id=None,
    )
    assert intel.measured_evidence_only is True
    assert "No valid winner" in intel.winner_summary
    fail_item = next(i for i in intel.candidates if i.candidate_id == "c-fail-1")
    assert fail_item.speedup is None
    assert fail_item.rank is None
    assert fail_item.stability is None
    assert "Failed numerical verification" in fail_item.outcome_explanation


def test_intelligence_api_auth_and_mcp_tool(database, monkeypatch):
    from app.main import app
    from app import mcp_server

    client = TestClient(app)
    bid = str(uuid4())
    assert client.get(f"/api/v1/candidates/batches/{bid}/intelligence").status_code == 401

    monkeypatch.setenv("OPERATORLAB_API_URL", "http://configured.internal:8000")
    monkeypatch.setattr(httpx, "get", lambda url, **k: httpx.Response(200, json={"batch_id": "b-9", "measured_evidence_only": True}))
    res = mcp_server.api_get_batch_intelligence("b-9", token="tok-123")
    assert res.is_error is False
    assert res.structured_content["measured_evidence_only"] is True
