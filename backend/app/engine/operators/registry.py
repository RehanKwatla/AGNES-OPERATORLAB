from app.engine.operators.prefix_scan import BASELINE_SOURCE as SCAN_BASELINE
from app.engine.operators.prefix_scan import ENTRY_POINT as SCAN_ENTRY
from app.engine.operators.prefix_scan import OPERATOR_NAME as SCAN_NAME
from app.engine.operators.radix4_fft import BASELINE_SOURCE as FFT_BASELINE
from app.engine.operators.radix4_fft import ENTRY_POINT as FFT_ENTRY
from app.engine.operators.radix4_fft import OPERATOR_NAME as FFT_NAME
from app.engine.operators.tree_reduction import BASELINE_SOURCE as TREE_BASELINE
from app.engine.operators.tree_reduction import ENTRY_POINT as TREE_ENTRY
from app.engine.operators.tree_reduction import OPERATOR_NAME as TREE_NAME
from app.engine.operators.layer_norm import BASELINE_SOURCE as LAYER_BASELINE
from app.engine.operators.layer_norm import ENTRY_POINT as LAYER_ENTRY
from app.engine.operators.layer_norm import OPERATOR_NAME as LAYER_NAME
from app.engine.operators.dot_product import BASELINE_SOURCE as DOT_BASELINE
from app.engine.operators.dot_product import ENTRY_POINT as DOT_ENTRY
from app.engine.operators.dot_product import OPERATOR_NAME as DOT_NAME
from app.engine.operators.dense_matmul import BASELINE_SOURCE as DENSE_BASELINE
from app.engine.operators.dense_matmul import ENTRY_POINT as DENSE_ENTRY
from app.engine.operators.dense_matmul import OPERATOR_NAME as DENSE_NAME
from app.engine.operators.sparse_matmul import BASELINE_SOURCE as SPARSE_BASELINE
from app.engine.operators.sparse_matmul import ENTRY_POINT as SPARSE_ENTRY
from app.engine.operators.sparse_matmul import OPERATOR_NAME as SPARSE_NAME


class OperatorBinding:
    def __init__(self, name: str, entry_point: str, baseline_source: str, matrix_format: str) -> None:
        self.name = name
        self.entry_point = entry_point
        self.baseline_source = baseline_source
        self.matrix_format = matrix_format


REGISTRY: dict[str, OperatorBinding] = {
    SPARSE_NAME: OperatorBinding(SPARSE_NAME, SPARSE_ENTRY, SPARSE_BASELINE, "csr"),
    "sparse-gemm": OperatorBinding(SPARSE_NAME, SPARSE_ENTRY, SPARSE_BASELINE, "csr"),
    DENSE_NAME: OperatorBinding(DENSE_NAME, DENSE_ENTRY, DENSE_BASELINE, "dense"),
    "blocked-gemm": OperatorBinding(DENSE_NAME, DENSE_ENTRY, DENSE_BASELINE, "dense"),
    DOT_NAME: OperatorBinding(DOT_NAME, DOT_ENTRY, DOT_BASELINE, "vector"),
    LAYER_NAME: OperatorBinding(LAYER_NAME, LAYER_ENTRY, LAYER_BASELINE, "layer-norm"),
    TREE_NAME: OperatorBinding(TREE_NAME, TREE_ENTRY, TREE_BASELINE, "reduction"),
    SCAN_NAME: OperatorBinding(SCAN_NAME, SCAN_ENTRY, SCAN_BASELINE, "scan"),
    FFT_NAME: OperatorBinding(FFT_NAME, FFT_ENTRY, FFT_BASELINE, "fft"),
}


def get_operator(name: str) -> OperatorBinding:
    try:
        return REGISTRY[name]
    except KeyError as exc:
        known = ", ".join(sorted(set(REGISTRY)))
        raise KeyError(f"Unknown operator {name!r}. Known operators: {known}.") from exc
