PROMPT_VERSION = "agnes-operatorlab-v1"


def analysis_messages(*, operator: str, source: str, rows: int, cols: int, density: float | None) -> list[dict]:
    return [
        {
            "role": "system",
            "content": (
                "You review numerical kernel source. Respond with JSON only: "
                '{"summary":"...","findings":[{"severity":"info|low|medium|high","title":"...","evidence":"...","action":"...","measured":false}]}. '
                "Do not claim a measured runtime bottleneck. measured must be false unless the user message includes profiler samples."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Operator: {operator}\nDimensions: {rows} x {cols}\nDensity: {density}\n"
                "No profiler samples are attached.\nSource:\n"
                f"{source}"
            ),
        },
    ]


def suggestion_messages(*, operator: str, source: str) -> list[dict]:
    return [
        {
            "role": "system",
            "content": (
                "Propose one Python function named sparse_gemm(A, B) for SciPy CSR matrices. "
                "Respond with JSON only: {\"source\":\"...\"}. Do not claim a measured speedup."
            ),
        },
        {"role": "user", "content": f"Operator: {operator}\nCurrent source:\n{source}"},
    ]
