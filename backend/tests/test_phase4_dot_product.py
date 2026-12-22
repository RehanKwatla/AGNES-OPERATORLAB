import json
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app.ai.candidate_generator import generate_candidates
from app.ai.schemas import CandidateGenerationRequest
from app.ai.strategy_taxonomy import classify_candidate_strategy
from app.config import get_settings
from app.core.capabilities import generation_supported_operators, get_capability

DOT_BASELINE = (
    "import numpy as np\n"
    "def dot_product(a, b):\n"
    "    total = a.dtype.type(0)\n"
    "    for i in range(a.shape[0]):\n"
    "        total = total + a[i] * b[i]\n"
    "    return np.asarray(total)\n"
)


def test_operator_capability_registry():
    supported = generation_supported_operators()
    assert supported == {"sparse-gemm", "dot-product"}
    assert get_capability("dot-product").entry_point == "dot_product"
    assert get_capability("dot-product").requires_density is False
    assert get_capability("sparse-gemm").requires_density is True
    assert get_capability("blocked-gemm").candidate_generation_supported is False
    assert get_capability("layer-normalization").candidate_generation_supported is False


def test_dot_product_strategy_classification_and_mismatch():
    samples = {
        "dot_numpy_blas": "import numpy as np\ndef dot_product(a, b):\n    return np.dot(a, b)\n",
        "dot_vectorized_sum": "import numpy as np\ndef dot_product(a, b):\n    return np.sum(a * b)\n",
        "dot_scalar_loop": DOT_BASELINE,
        "dot_builtin_sum": "def dot_product(a, b):\n    return sum(x * y for x, y in zip(a, b))\n",
        "dot_compensated_or_blocked": "def dot_product(a, b):\n    kahan_sum = 0.0\n    return kahan_sum\n",
    }
    for expected, src in samples.items():
        cls = classify_candidate_strategy(src, operator_code="dot-product")
        assert cls.category == expected
        assert cls.evidence_source == "ast_verified"

    mismatch = classify_candidate_strategy(
        samples["dot_numpy_blas"],
        claimed_note="Pure scalar loop implementation",
        operator_code="dot-product",
    )
    assert mismatch.category == "dot_numpy_blas"
    assert mismatch.claim_matches_ast is False


def test_dot_product_candidate_generation_validation_and_dedup(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")

    contents = [
        json.dumps({"source": "import numpy as np\ndef dot_product(a, b):\n    return np.dot(a, b)\n", "strategy": "blas"}),
        json.dumps({"source": "import numpy as np\ndef dot_product(a, b):\n    # dup\n    return np.dot(a, b)\n", "strategy": "dup"}),
        json.dumps({"source": "import numpy as np\ndef dot_product(a, b):\n    return np.sum(a * b)\n", "strategy": "vec sum"}),
        json.dumps({"source": "def wrong_fn(a, b):\n    return 0\n", "strategy": "wrong sig"}),
        json.dumps({"source": "def dot_product(a, b)\n    return 0\n", "strategy": "bad syntax"}),
    ]

    transport = httpx.MockTransport(
        lambda _r: httpx.Response(
            200,
            json={
                "id": "resp-dot",
                "model": "agnes-2.5-flash",
                "choices": [{"index": i, "message": {"content": c}} for i, c in enumerate(contents)],
                "usage": {"prompt_tokens": 25, "completion_tokens": 90},
            },
        )
    )
    req = CandidateGenerationRequest(source_code=DOT_BASELINE, function_name="dot_product")
    res = generate_candidates(req, operator="dot-product", rows=128, transport=transport)
    batch = res.batch
    assert batch.operator == "dot-product"
    assert batch.function_name == "dot_product"
    assert batch.unique_candidates == 2
    assert batch.candidates[1].is_duplicate is True
    assert batch.candidates[3].validation_status == "invalid_signature"
    assert batch.candidates[4].validation_status == "invalid_syntax"


def test_e2e_dot_product_batch_db_sandbox_verification_and_intelligence(database, monkeypatch):
    from app.main import app

    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")
    monkeypatch.setattr(settings, "rq_async", False)

    client = TestClient(app)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"dot-{uuid4().hex[:8]}@example.com", "password": "strong-password-123", "display_name": "Dot"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    project_id = client.post("/api/v1/projects", json={"name": "Dot Proj", "description": "dot"}, headers=headers).json()["id"]
    ops = client.get("/api/v1/operators?limit=50").json()["items"]
    dot_op = next(o for o in ops if o["code"] == "dot-product")
    exp = client.post(
        "/api/v1/experiments",
        json={
            "project_id": project_id,
            "operator_id": dot_op["id"],
            "name": "Dot E2E",
            "rows": 128,
            "cols": 1,
            "inner_dim": 1,
            "seed": 3,
            "dtype": "float64",
            "atol": 1e-6,
        },
        headers=headers,
    )
    assert exp.status_code == 201
    exp_id = exp.json()["id"]

    contents = [
        json.dumps({"source": "import numpy as np\ndef dot_product(a, b):\n    return np.dot(a, b)\n", "strategy": "np.dot"}),
        json.dumps({"source": "import numpy as np\ndef dot_product(a, b):\n    return np.sum(a * b)\n", "strategy": "sum"}),
        json.dumps({"source": "import numpy as np\ndef dot_product(a, b):\n    return np.asarray(0.0)\n", "strategy": "wrong"}),
        json.dumps({"source": "import numpy as np\ndef dot_product(a, b):\n    # dup\n    return np.dot(a, b)\n", "strategy": "dup"}),
        json.dumps({"source": "def dot_product(a):\n    return 0\n", "strategy": "bad sig"}),
    ]

    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda self, url, **kw: httpx.Response(
            200,
            json={
                "id": "resp-dot-e2e",
                "model": "agnes-2.5-flash",
                "choices": [{"index": i, "message": {"content": c}} for i, c in enumerate(contents)],
                "usage": {"prompt_tokens": 30, "completion_tokens": 100},
            },
        ),
    )

    gen = client.post(
        f"/api/v1/experiments/{exp_id}/candidates/generate",
        json={"source_code": DOT_BASELINE, "function_name": "dot_product"},
        headers=headers,
    )
    assert gen.status_code == 202
    batch_id = gen.json()["batch_id"]

    intel = client.get(f"/api/v1/candidates/batches/{batch_id}/intelligence", headers=headers)
    assert intel.status_code == 200
    body = intel.json()
    assert body["measured_evidence_only"] is True
    assert body["diversity"]["distinct_strategies"] >= 2
    passing = [c for c in body["candidates"] if c["verification_status"] == "pass"]
    failing = [c for c in body["candidates"] if c["verification_status"] == "fail"]
    assert len(passing) == 2
    assert len(failing) == 1
    assert failing[0]["rank"] is None
    assert failing[0]["speedup"] is None
    assert sorted(c["rank"] for c in passing) == [1, 2]
