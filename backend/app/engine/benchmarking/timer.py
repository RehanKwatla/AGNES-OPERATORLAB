"""Wall-clock samples are taken in the worker with time.perf_counter.

The parent never invents a sample. Warmup iterations are counted separately
and are not included in the lists this module summarizes.
"""

TIMING_METHOD = "perf_counter"
DEVICE = "cpu"
