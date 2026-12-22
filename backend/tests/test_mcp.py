from app.mcp_server import (
    APP_URI,
    list_operators,
    open_operatorlab_workbench,
    verify_and_benchmark_kernel,
    workbench_ui,
)


def test_mcp_list_operators_and_ui_resource():
    all_ops = list_operators()
    assert len(all_ops.structured_content["operators"]) == 15

    exec_ops = list_operators(executable_only=True)
    codes = {op["code"] for op in exec_ops.structured_content["operators"]}
    assert {"sparse-gemm", "blocked-gemm"}.issubset(codes)

    workbench = open_operatorlab_workbench(operator="blocked-gemm")
    assert workbench.structured_content["selected_operator"] == "blocked-gemm"

    html = workbench_ui()
    assert "AGNES OperatorLab" in html
    assert APP_URI.startswith("ui://")


def test_mcp_verify_and_benchmark_kernel_dense_and_catalog_rejection():
    rejected = verify_and_benchmark_kernel(operator="flash-attention")
    assert rejected.is_error is True
    assert rejected.structured_content["execution_status"] == "rejected"

    passed = verify_and_benchmark_kernel(
        operator="blocked-gemm",
        candidate_source="def dense_gemm(A, B):\n    return A @ B\n",
        rows=4,
        cols=4,
        inner=4,
        samples=1,
        warmup=0,
    )
    assert passed.is_error is False
    assert passed.structured_content["execution_status"] == "succeeded"
    assert passed.structured_content["verification_status"] == "pass"
    assert passed.structured_content["max_absolute_error"] <= 1e-6
