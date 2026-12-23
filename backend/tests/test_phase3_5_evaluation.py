import math
from uuid import uuid4

from fastapi.testclient import TestClient

from app.ai.candidate_diversity import ast_similarity
from app.ai.candidate_intelligence import compute_benchmark_stability
from app.ai.strategy_taxonomy import classify_candidate_strategy


def test_all_seven_canonical_strategy_categories():
    samples = {
        "csr_direct_dispatch": "def sparse_gemm(A, B):\n    return A @ B\n",
        "csr_traversal_opt": (
            "def sparse_gemm(A, B):\n"
            "    for i in range(A.shape[0]):\n"
            "        for p in range(A.indptr[i], A.indptr[i + 1]):\n"
            "            k = A.indices[p]\n"
            "    return None\n"
        ),
        "loop_restructuring": (
            "def sparse_gemm(A, B):\n"
            "    for i in range(4):\n"
            "        for j in range(4):\n"
            "            pass\n"
            "    return None\n"
        ),
        "memory_locality_blocking": (
            "def sparse_gemm(A, B):\n"
            "    block_size = 16\n"
            "    for i in range(0, 32, block_size):\n"
            "        pass\n"
            "    return A @ B\n"
        ),
        "reduced_allocations": (
            "import numpy as np\n"
            "def sparse_gemm(A, B):\n"
            "    buf = np.empty((2, 2))\n"
            "    return buf\n"
        ),
        "vectorized_accumulation": (
            "import numpy as np\n"
            "def sparse_gemm(A, B):\n"
            "    return np.multiply(A, B)\n"
        ),
        "hybrid_or_custom": "def sparse_gemm(A, B):\n    return custom_spgemm(A, B)\n",
    }
    for expected_cat, code in samples.items():
        res = classify_candidate_strategy(code)
        assert res.category == expected_cat, f"Expected {expected_cat}, got {res.category} ({res.ast_signals})"
        assert res.evidence_source == "ast_verified"


def test_labelled_structural_diversity_dataset():
    base = "def sparse_gemm(A, B):\n    return A @ B\n"
    exact_dup = "def sparse_gemm(A, B):\n    return A @ B\n"
    fmt_var = "def sparse_gemm(  A ,  B  ):\n\n    return   A  @  B\n"
    renamed = "def sparse_gemm(left, right):\n    return left @ right\n"
    minor_struct = "def sparse_gemm(A, B):\n    out = A @ B\n    return out\n"
    diff_strat = (
        "import numpy as np\n"
        "def sparse_gemm(A, B):\n"
        "    for i in range(A.shape[0]):\n"
        "        for p in range(A.indptr[i], A.indptr[i + 1]):\n"
        "            pass\n"
        "    return np.empty(A.shape)\n"
    )
    assert ast_similarity(base, exact_dup) == 1.0
    assert ast_similarity(base, fmt_var) == 1.0
    assert ast_similarity(base, renamed) == 1.0
    sim_minor = ast_similarity(base, minor_struct)
    sim_diff = ast_similarity(base, diff_strat)
    assert 0.5 < sim_minor < 1.0
    assert sim_diff < 0.5


def test_benchmark_stability_edge_cases():
    assert compute_benchmark_stability(None).rating == "insufficient_samples"
    assert compute_benchmark_stability([]).sample_count == 0
    assert compute_benchmark_stability([0.01]).rating == "insufficient_samples"
    assert compute_benchmark_stability([math.nan, -1.0, math.inf]).sample_count == 0

    zero_vals = compute_benchmark_stability([0.0, 0.0, 0.0])
    assert zero_vals.cv == 0.0
    assert zero_vals.rating == "stable"

    outlier = compute_benchmark_stability([0.01, 0.01, 0.01, 0.10])
    assert outlier.rating == "noisy"
    assert outlier.cv is not None and outlier.cv > 0.15
    assert outlier.iqr_seconds is not None


def test_intelligence_api_invalid_and_non_owner_ids(database):
    from app.main import app

    client = TestClient(app)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"p35-{uuid4().hex[:8]}@example.com", "password": "strong-password-123", "display_name": "P35"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert client.get(f"/api/v1/candidates/batches/{uuid4()}/intelligence", headers=headers).status_code == 404
    assert client.get("/api/v1/candidates/batches/not-a-uuid/intelligence", headers=headers).status_code == 422
