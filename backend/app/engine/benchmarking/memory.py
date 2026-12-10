"""Resident set size and Python tracemalloc peaks are different measurements."""

import sys


def rss_to_bytes(ru_maxrss: int) -> int:
    """Linux reports ru_maxrss in kilobytes. macOS reports bytes."""
    if sys.platform == "darwin":
        return int(ru_maxrss)
    return int(ru_maxrss) * 1024


RSS_MEANING = "process resident set size, not a GPU measurement"
TRACEMALLOC_MEANING = "tracemalloc peak of the Python allocator inside the worker, not resident set size"
