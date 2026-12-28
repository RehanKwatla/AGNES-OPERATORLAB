import json
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app.ai.candidate_generator import generate_candidates
from app.ai.schemas import CandidateGenerationRequest
from app.ai.strategy_taxonomy import classify_candidate_strategy
from app.config import get_settings
from app.core.capabilities import generation_supported_operators, get_capability

LN_BASELINE = (
    "import numpy as np\n"
    "def layer_norm(x, eps):\n"
    "    count = x.shape[0]\n"
    "    total = x.dtype.type(0)\n"
    "    for i in range(count):\n"
    "        total = total + x[i]\n"
    "    mean = total / count\n"
    "    sq = x.dtype.type(0)\n"
    "    for i in range(count):\n"
    "        d = x[i] - mean\n"
    "        sq = sq + d * d\n"
    "    return (x - mean) / np.sqrt(sq / count + eps)\n"
)


def test_capability_registry_enables_layer_norm_keeps_blocked_gemm_disabled():
    assert {"sparse-gemm", "dot-product", "layer-normalization", "blocked-gemm"}.issubset(generation_supported_operators())
    assert "radix-4-fft" not in generation_supported_operators()
    assert get_capability("layer-normalization").entry_point == "layer_norm"
    assert get_capability("layer-normalization").requires_density is False
    assert get_capability("blocked-gemm").candidate_generation_supported is True


def test_layer_norm_strategy_classification_and_mismatch():
    samples = {
        "ln_vectorized_numpy": "import numpy as np\ndef layer_norm(x, eps):\n    return (x - np.mean(x)) / np.sqrt(np.var(x) + eps)\n",
        "ln_centered_two_pass": "import numpy as np\ndef layer_norm(x, eps):\n    centered = x - np.mean(x)\n    return centered / np.sqrt(np.mean(centered ** 2) + eps)\n",
        "ln_welford_online": "def layer_norm(x, eps):\n    m2 = 0.0\n    for v in x:\n        pass\n    return x\n",
        "ln_fused_single_pass": "import numpy as np\ndef layer_norm(x, eps):\n    inv_std = 1.0 / np.sqrt(np.var(x) + eps)\n    return (x - np.mean(x)) * inv_std\n",
        "ln_float64_accumulation": "import numpy as np\ndef layer_norm(x, eps):\n    xf = x.astype(np.float64)\n    return ((xf - np.mean(xf)) / np.sqrt(np.var(xf) + eps)).astype(x.dtype)\n",
        "ln_scalar_loops": LN_BASELINE,
    }
    for expected, src in samples.items():
        cls = classify_candidate_strategy(src, operator_code="layer-normalization")
        assert cls.category == expected
        assert cls.evidence_source == "ast_verified"

    mismatch = classify_candidate_strategy(
        samples["ln_vectorized_numpy"],
        claimed_note="Pure Welford online algorithm",
        operator_code="layer-normalization",
    )
    assert mismatch.category == "ln_vectorized_numpy"
    assert mismatch.claim_matches_ast is False


def test_layer_norm_candidate_generation_and_dedup(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")

    contents = [
        json.dumps({"source": "import numpy as np\ndef layer_norm(x, eps):\n    return (x - np.mean(x)) / np.sqrt(np.var(x) + eps)\n", "strategy": "vec"}),
        json.dumps({"source": "import numpy as np\ndef layer_norm(x, eps):\n    # dup\n    return (x - np.mean(x)) / np.sqrt(np.var(x) + eps)\n", "strategy": "dup"}),
        json.dumps({"source": "import numpy as np\ndef layer_norm(x, eps):\n    centered = x - np.mean(x)\n    return centered / np.sqrt(np.mean(centered ** 2) + eps)\n", "strategy": "two pass"}),
        json.dumps({"source": "def bad_name(x, eps):\n    return x\n", "strategy": "bad sig"}),
        json.dumps({"source": "def layer_norm(x, eps)\n    return x\n", "strategy": "bad syntax"}),
    ]
    transport = httpx.MockTransport(
        lambda _r: httpx.Response(
            200,
            json={
                "id": "resp-ln",
                "model": "agnes-2.5-flash",
                "choices": [{"index": i, "message": {"content": c}} for i, c in enumerate(contents)],
                "usage": {"prompt_tokens": 30, "completion_tokens": 110},
            },
        )
    )
    req = CandidateGenerationRequest(source_code=LN_BASELINE, function_name="layer_norm")
    res = generate_candidates(req, operator="layer-normalization", rows=128, transport=transport)
    assert res.batch.operator == "layer-normalization"
    assert res.batch.function_name == "layer_norm"
    assert res.batch.unique_candidates == 2
    assert res.batch.candidates[1].is_duplicate is True
    assert res.batch.candidates[3].validation_status == "invalid_signature"
    assert res.batch.candidates[4].validation_status == "invalid_syntax"


def test_e2e_layer_norm_batch_db_sandbox_verification_and_ranking(database, monkeypatch):
    from app.main import app

    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")
    monkeypatch.setattr(settings, "rq_async", False)

    client = TestClient(app)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"ln-{uuid4().hex[:8]}@example.com", "password": "strong-password-123", "display_name": "LN"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    project_id = client.post("/api/v1/projects", json={"name": "LN Proj", "description": "ln"}, headers=headers).json()["id"]
    ops = client.get("/api/v1/operators?limit=50").json()["items"]
    ln_op = next(o for o in ops if o["code"] == "layer-normalization")
    exp = client.post(
        "/api/v1/experiments",
        json={
            "project_id": project_id,
            "operator_id": ln_op["id"],
            "name": "LN E2E",
            "rows": 128,
            "cols": 1,
            "inner_dim": 1,
            "seed": 5,
            "dtype": "float64",
            "atol": 1e-6,
        },
        headers=headers,
    )
    assert exp.status_code == 201
    exp_id = exp.json()["id"]

    contents = [
        json.dumps({"source": "import numpy as np\ndef layer_norm(x, eps):\n    return (x - np.mean(x)) / np.sqrt(np.var(x) + eps)\n", "strategy": "vec"}),
        json.dumps({"source": "import numpy as np\ndef layer_norm(x, eps):\n    centered = x - np.mean(x)\n    return centered / np.sqrt(np.mean(centered ** 2) + eps)\n", "strategy": "centered"}),
        json.dumps({"source": "import numpy as np\ndef layer_norm(x, eps):\n    return np.zeros_like(x)\n", "strategy": "wrong"}),
        json.dumps({"source": "import numpy as np\ndef layer_norm(x, eps):\n    # dup\n    return (x - np.mean(x)) / np.sqrt(np.var(x) + eps)\n", "strategy": "dup"}),
        json.dumps({"source": "def layer_norm(x):\n    return x\n", "strategy": "bad sig"}),
    ]
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda self, url, **kw: httpx.Response(
            200,
            json={
                "id": "resp-ln-e2e",
                "model": "agnes-2.5-flash",
                "choices": [{"index": i, "message": {"content": c}} for i, c in enumerate(contents)],
                "usage": {"prompt_tokens": 30, "completion_tokens": 110},
            },
        ),
    )

    gen = client.post(
        f"/api/v1/experiments/{exp_id}/candidates/generate",
        json={"source_code": LN_BASELINE, "function_name": "layer_norm"},
        headers=headers,
    )
    assert gen.status_code == 202
    intel = client.get(f"/api/v1/candidates/batches/{gen.json()['batch_id']}/intelligence", headers=headers)
    assert intel.status_code == 200
    body = intel.json()
    passing = [c for c in body["candidates"] if c["verification_status"] == "pass"]
    failing = [c for c in body["candidates"] if c["verification_status"] == "fail"]
    assert len(passing) == 2
    assert len(failing) == 1
    assert failing[0]["rank"] is None
    assert failing[0]["speedup"] is None
    assert sorted(c["rank"] for c in passing) == [1, 2]
