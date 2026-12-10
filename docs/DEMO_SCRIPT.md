# Demo script

This script uses the local API and the real sandbox. It does not call Agnes unless `AGNES_API_KEY` is set on the server. A missing key must show an error and still leave the saved experiment on screen.

1. Start Postgres, Redis, the API, and `npm run dev` as in [SETUP.md](SETUP.md).
2. Sign in as `rehan.khan@atlas-research.dev` / `operatorlab-local-demo`, or register a new account.
3. Create a project.
4. Save a Sparse GEMM experiment, about 8 by 8, density 0.25, seed 11, absolute tolerance `1e-6`.
5. Leave the candidate as `return A @ B` and run it. The verification status should be `pass`, and the maximum absolute error should be a measured value at or under the tolerance. The speedup should match `baseline median / candidate median` from that run.
6. Save this candidate and run again:

```python
def sparse_gemm(A, B):
    return (A @ B) * 0
```

The process should finish and the verification status should be `fail`. Speedup should be blank. Do not describe this run as an optimization.

7. Request analysis without an Agnes key. The page should show that Agnes is not configured. The experiment should still be listed.
8. Export history. The file should contain the two experiments, with a speedup only on the passing run.

Do not read speedup, error, or token counts from this document. Read them from the run result on screen.
