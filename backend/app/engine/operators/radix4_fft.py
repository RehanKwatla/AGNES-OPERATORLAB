BASELINE_SOURCE = '''import numpy as np

def radix4_fft(values, _unused=None):
    """Naive O(N^2) DFT baseline. This is the baseline, not the trusted reference."""
    n = values.shape[0]
    k = np.arange(n)[:, None]
    j = np.arange(n)[None, :]
    w = np.exp(-2j * np.pi * k * j / n)
    return w @ values
'''

ENTRY_POINT = "radix4_fft"
OPERATOR_NAME = "radix-4-fft"
