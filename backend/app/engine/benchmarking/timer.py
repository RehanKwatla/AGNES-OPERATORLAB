"""Trusted wall samples cover one isolated worker process per invocation.

The host supervisor owns the monotonic clock. Each sample includes process
startup, sandbox setup, candidate import, one call, result serialization, and
process exit. Child-reported timing is never used.
"""

TIMING_METHOD = "host_wall_process"
DEVICE = "cpu"
