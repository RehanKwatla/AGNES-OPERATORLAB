BASELINE_SOURCE = '''import numpy as np

def fir_convolution(signal, kernel):
    """Scalar loop 1D FIR filter (mode='same'). This is the baseline, not the trusted reference."""
    n = signal.shape[0]
    k = kernel.shape[0]
    out_len = max(n, k)
    start = (min(n, k) - 1) // 2
    out = np.zeros(out_len, dtype=np.result_type(signal.dtype, kernel.dtype))
    for i in range(out_len):
        m = i + start
        acc = out.dtype.type(0)
        for j in range(k):
            idx = m - j
            if 0 <= idx < n:
                acc = acc + signal[idx] * kernel[j]
        out[i] = acc
    return out
'''

ENTRY_POINT = "fir_convolution"
OPERATOR_NAME = "fir-convolution"
