# AGNES OperatorLab Mathematical Formula Reference

## 1. Introduction and mathematical scope

This source audit describes the implementation at commit 80b9421. It covers numerical kernels, reference oracles, validation, provider requests, ranking, benchmarking, sandbox limits, test constructions and interface calculations. Application code is unchanged. The reference distinguishes the active worker runner from the older core sparse engine. It describes source behavior without claiming a live provider or deployment test.

An entry is a formula family or an algorithmic expression with one shared implementation and purpose. Related equations are grouped where they are calculated together. Counts include test expressions, illustrative references and explicitly absent features. They do not count each arithmetic operator, repeated occurrence or numerical literal separately. Binary assets, dependency implementations, generated build artifacts and external service internals are outside the source audit.

The audit uses five mutually exclusive statuses. Implemented locally includes expressions executed through local library calls and test code. Delegated describes an external operation whose internals are opaque. Configuration only denotes parameter bounds or recommendations without the corresponding numerical algorithm. Theoretical reference only denotes explanatory equations or source-derived complexity bounds. Not implemented identifies requested features absent from the named baseline or interface.

## 2. Mathematical architecture of AGNES

The registry binds each operator to baseline source and a callable name. The runner builds seeded inputs, writes a payload and invokes separate reference, baseline and candidate workers. The reference uses NumPy or SciPy operations. Candidate and baseline timings are measured after warmup. The comparator checks the candidate against the oracle, while the runner also checks the baseline and repeatability. A passing suite permits publication of speedup. Candidate generation sends sampling parameters to the external provider, parses the returned source, removes normalized duplicates and evaluates valid unique candidates. Selection uses a correctness gate followed by median latency and maximum absolute error.

The active baseline is frequently a Python loop, while the oracle uses compiled numerical routines. Some baseline operations already dispatch to NumPy on rows or arrays. A measured speedup therefore includes interpreter, allocation, tracing and library effects. It does not establish an asymptotic improvement.

The eight generation-supported operators are sparse GEMM, blocked GEMM, dot product, layer normalization, tree reduction, prefix scan, FIR convolution and finite difference. The execution registry additionally contains a radix-4-fft name with a dense DFT baseline. See O10 and C09.

## 3. Numerical operator formulas

Inputs from the runner use float32 or float64 and positive dimensions within its configured bounds. Vector operands have equal generated lengths; matrix inner dimensions agree. Baseline functions generally assume compatible shapes rather than validating them independently. Floating-point accumulation order and dtype can differ from the oracle. Sparse outputs are dense in the current baseline. Empty vectors are not generated for layer normalization, whose division by count requires a nonzero length. Finite difference returns no boundary values. The formulas below describe the baseline, with oracle differences noted explicitly.

### O01 — Dot product

**Mathematical expression**

$$
s=\sum_{i=0}^{n-1}a_i b_i
$$

**Meaning**

Scalar inner product without conjugation.

**Symbols**

a,b vectors; n=len(a); s accumulator.

**Implementation**

total starts at a.dtype.type(0); a Python loop adds each product. No vectorized candidate is guaranteed.

**Source location**

backend/app/engine/operators/dot_product.py:3-8; backend/app/engine/sandbox.py:91-92

**Example**

(1,2)·(3,4)=11.

**Implementation status**

Implemented locally.

### O02 — Dense matrix multiplication

**Mathematical expression**

$$
C_{ij}=\sum_{p=0}^{K-1} A_{ip}B_{pj}
$$

**Meaning**

Matrix product.

**Symbols**

A is M×K, B is K×N, C is M×N.

**Implementation**

The baseline initializes C to zero and loops over i,p, updating the whole output row with A[i,p]*B[p,:]. The blocked-gemm alias uses this same baseline. No tile size or tile boundaries are implemented here.

**Source location**

backend/app/engine/operators/dense_matmul.py:3-11; backend/app/engine/operators/registry.py:38-49

**Example**

[[1,2]] × [[3],[4]] = [[11]].

**Implementation status**

Implemented locally.

### O03 — Sparse matrix multiplication

**Mathematical expression**

$$
C_{ij}=\sum_{q=\mathrm{indptr}[i]}^{\mathrm{indptr}[i+1]-1} d_q B_{\mathrm{indices}[q],j}
$$

**Meaning**

Multiply a CSR left matrix by the right matrix.

**Symbols**

d is CSR data; indices stores columns; indptr stores row offsets; i,j are output indices.

**Implementation**

Both operands are converted to CSR. Each stored left entry scales a dense view of the corresponding right row into a dense output. Implicit zeros are skipped. Explicit stored zeros are not explicitly filtered.

**Source location**

backend/app/engine/operators/sparse_matmul.py:3-17; backend/app/core/sparse_gemm.py:29-52

**Example**

A=[[0,2]], B=[[3],[4]] gives [[8]].

**Implementation status**

Implemented locally.

### O04 — Layer mean and variance

**Mathematical expression**

$$
\mu=\frac1n\sum_i x_i,\quad v=\frac1n\sum_i(x_i-\mu)^2
$$

**Meaning**

Population variance of a vector.

**Symbols**

n is vector length, x input, μ mean, v variance.

**Implementation**

The baseline uses scalar accumulation and divides by n for both quantities. This is not sample variance.

**Source location**

backend/app/engine/operators/layer_norm.py:9-29

**Example**

For (1,3), μ=2 and v=1.

**Implementation status**

Implemented locally.

### O05 — Layer normalization

**Mathematical expression**

$$
y_i=(x_i-\mu)/\sqrt{v+\epsilon},\quad \epsilon=10^{-5}
$$

**Meaning**

Stabilized normalization.

**Symbols**

y is output; μ and v are defined in O04; ε is the stabilizer.

**Implementation**

The baseline emits normalized values without learned scale or bias. Runner supplies the epsilon used by the oracle.

**Source location**

backend/app/engine/operators/layer_norm.py:9-29; backend/app/engine/sandbox.py:94-98

**Example**

For (1,3), outputs are approximately (-0.999995,0.999995).

**Implementation status**

Implemented locally.

### O06 — Reduction

**Mathematical expression**

$$
s_0=0,\quad s_{i+1}=s_i+x_i,\quad R=s_n
$$

**Meaning**

Sum of vector elements.

**Symbols**

s is the running accumulator; x has n entries.

**Implementation**

The named tree-reduction baseline is a sequential loop, with no pairwise tree or parallel execution.

**Source location**

backend/app/engine/operators/tree_reduction.py:3-8

**Example**

(1,2,3) gives 6.

**Implementation status**

Implemented locally.

### O07 — Inclusive prefix scan

**Mathematical expression**

$$
y_i=\sum_{j=0}^{i}x_j
$$

**Meaning**

Inclusive cumulative sum.

**Symbols**

i is the output index from 0 to n−1.

**Implementation**

The baseline updates a running total before storing each output. No parallel scan is present in this baseline.

**Source location**

backend/app/engine/operators/prefix_scan.py:3-10

**Example**

(2,3,4) gives (2,5,9).

**Implementation status**

Implemented locally.

### O08 — Same-mode FIR convolution

**Mathematical expression**

$$
L=\max(n,k),\quad h=\lfloor(\min(n,k)-1)/2\rfloor,\quad y_i=\sum_{j=0}^{k-1}\mathbf1_{0\le i+h-j<n}\,x_{i+h-j}w_j
$$

**Meaning**

Cropped discrete convolution with zero extension.

**Symbols**

n is signal length, k kernel length, w kernel, h crop offset, 0≤i<L. Terms outside the signal are omitted.

**Implementation**

The baseline loops over i and j and uses idx=i+h−j. The crop starts at floor((min(n,k)−1)/2), including even lengths. Output length follows NumPy same mode even when the kernel is longer. Empty inputs are outside the NumPy oracle domain.

**Source location**

backend/app/engine/operators/fir_convolution.py:3-18; backend/app/engine/sandbox.py:109-110

**Example**

For x=(1,2,3), w=(1,1), h=0 and y=(1,3,5).

**Implementation status**

Implemented locally.

### O09 — Central finite difference

**Mathematical expression**

$$
y_i=(x_{i+1}-x_{i-1})/2,\quad 1\le i<n-1
$$

**Meaning**

Centered first difference on interior points.

**Symbols**

n is length; i indexes interior input positions. Output index is i−1.

**Implementation**

The baseline multiplies by 0.5. Unit spacing is implicit; endpoints are excluded. There is no configurable step or higher-order stencil.

**Source location**

backend/app/engine/operators/finite_difference.py:3-9; backend/app/engine/sandbox.py:112-114

**Example**

For (0,1,4,9), output is (2,4).

**Implementation status**

Implemented locally.

### O10 — Discrete Fourier transform baseline

**Mathematical expression**

$$
X_k=\sum_{j=0}^{n-1}x_j e^{-2\pi\mathrm{i}kj/n}
$$

**Meaning**

Unnormalized forward DFT.

**Symbols**

n is length, k frequency index, j input index, i imaginary unit.

**Implementation**

The radix-4-fft baseline constructs a dense exponential matrix and multiplies it by values. It is not a radix-4 FFT. The registry exposes it, while the generation request lists eight other operators.

**Source location**

backend/app/engine/operators/radix4_fft.py:3-9; backend/app/engine/operators/registry.py:38-49; backend/app/ai/schemas.py:45-58

**Example**

For (1,1), the result is (2,0), up to rounding.

**Implementation status**

Implemented locally.

## 4. AI generation and sampling mathematics

The provider receives temperature, top_p, max_tokens and, when supported, n. The client has no access to logits, token RNG state or the provider's sampling implementation. The conventional equations below are illustrative. A fixed experiment seed controls generated numerical inputs and does not seed provider generation. The nucleus_sampling_enabled flag gates candidate-batch creation. It does not implement token sampling locally. The public request defaults differ from the older nucleus_sampling_audit.md report, which cites 1024 tokens. The current schema defaults to 4096.

### A01 — Sampling parameters

**Mathematical expression**

$$
0<p\le1,\quad 0\le T\le2,\quad 64\le m\le8192
$$

**Meaning**

Validate requested generation settings.

**Symbols**

p=top_p, T=temperature, m=max_tokens in the API request.

**Implementation**

Pydantic defaults are 0.9, 0.7 and 4096. The client accepts a wider lower bound of 1 for max_tokens. These parameters are sent to the provider.

**Source location**

backend/app/ai/schemas.py:58-61; backend/app/ai/agnes_client.py:39-63; backend/app/ai/agnes_client.py:103-130

**Example**

p=0.9 is valid; p=0 is rejected.

**Implementation status**

Configuration only.

### A02 — Softmax reference

**Mathematical expression**

$$
q_i=\frac{e^{z_i}}{\sum_j e^{z_j}}
$$

**Meaning**

Illustrative token probability distribution.

**Symbols**

z are logits and q are probabilities over the vocabulary.

**Implementation**

No logits or softmax are computed locally. This is a standard reference equation; the provider's implementation is not observable.

**Source location**

backend/app/ai/agnes_client.py:103-130

**Example**

Equal logits over two tokens give (0.5,0.5).

**Implementation status**

Theoretical reference only.

### A03 — Temperature reference

**Mathematical expression**

$$
q_i(T)=\frac{e^{z_i/T}}{\sum_j e^{z_j/T}},\quad T>0
$$

**Meaning**

Illustrates temperature scaling.

**Symbols**

z are logits, T is temperature.

**Implementation**

Only T is transmitted. Provider treatment of T=0 and exact sampling internals are unspecified.

**Source location**

backend/app/ai/agnes_client.py:103-130

**Example**

Logits (0,2) become (0,1) at T=2 before softmax.

**Implementation status**

Theoretical reference only.

### A04 — Nucleus reference

**Mathematical expression**

$$
k=\min\{r:\sum_{i=1}^{r}q_{(i)}\ge p\},\quad \tilde q_{(i)}=q_{(i)}/\sum_{j=1}^k q_{(j)}\ (i\le k)
$$

**Meaning**

Illustrates top-p truncation and cumulative probability.

**Symbols**

q_(i) are probabilities sorted descending, p is the threshold, k is retained count.

**Implementation**

The client sends top_p; it does not sort, accumulate or renormalize tokens. Equation describes conventional nucleus sampling, not verified provider internals.

**Source location**

backend/app/ai/agnes_client.py:103-130

**Example**

For q=(0.6,0.3,0.1), p=0.8 retains two and renormalizes by 0.9.

**Implementation status**

Theoretical reference only.

### A05 — Provider sampling

**Mathematical expression**

$$
y\sim P_{\mathrm{provider}}(\cdot\mid\mathrm{prompt},p,T,m)
$$

**Meaning**

Provider produces a completion conditioned on the request.

**Symbols**

P denotes the external service distribution; y is completion text.

**Implementation**

Only the request and response are visible. The distribution is a notation for delegation, with no local probability evaluator or guarantee of independence.

**Source location**

backend/app/ai/agnes_client.py:103-130; backend/app/ai/agnes_client.py:142-173

**Example**

A request with top_p=0.9 may produce different text on repeated calls.

**Implementation status**

Delegated to external provider.

### A06 — Candidate count and fallback

**Mathematical expression**

$$
r=n-g,\quad n=5
$$

**Meaning**

Track requested and generated completions.

**Symbols**

n is API request count, g returned count, r remaining count.

**Implementation**

Client first requests n choices. For a recognized unsupported-n response it retries individually, or fills remaining choices when 0<g<n. Zero choices does not enter the partial-result fallback. Batch generation status counts generated text, not validity.

**Source location**

backend/app/ai/agnes_client.py:142-173; backend/app/ai/agnes_client.py:175-256; backend/app/ai/candidate_generator.py:222-295

**Example**

If two choices return, three remain.

**Implementation status**

Implemented locally.

### A07 — Candidate identity

**Mathematical expression**

$$
H_{\rm raw}=\mathrm{SHA256}(\mathrm{UTF8}(s)),\quad H_{\rm AST}=\mathrm{SHA256}(\mathrm{UTF8}(\mathrm{ASTdump}(s)))
$$

**Meaning**

Identify exact and structural duplicates.

**Symbols**

s is source; ASTdump excludes location attributes.

**Implementation**

Raw hash records source identity. Normalized AST hash supports deduplication; invalid syntax uses whitespace-stripped fallback. Candidate validation is separate.

**Source location**

backend/app/ai/response_parser.py:120-129; backend/app/ai/candidate_generator.py:136-143

**Example**

Changing whitespace can preserve the AST hash.

**Implementation status**

Implemented locally.

## 5. Numerical verification mathematics

The active comparator uses elementwise mixed tolerance, not a single maximum-relative-error threshold. Shape, candidate finiteness and dtype are separate gates. Matching empty arrays return success before the dtype gate. The runner normally prevents empty configured dimensions, though short finite-difference inputs can produce empty output. The reference is trusted and is not separately checked for finiteness. No RMS error is reported by this comparator.

### V01 — Absolute and relative error

**Mathematical expression**

$$
d_i=|c_i-r_i|,\quad e_i=d_i/\max(|r_i|,10^{-15})
$$

**Meaning**

Measure pointwise discrepancies.

**Symbols**

c is candidate, r reference; absolute value is complex magnitude when needed.

**Implementation**

Comparator casts to float64 or complex128 before subtraction. Relative error uses a floor, including at zero reference.

**Source location**

backend/app/engine/verification/comparator.py:39-51

**Example**

c=1.01, r=1 gives d≈0.01, e≈0.01.

**Implementation status**

Implemented locally.

### V02 — Error aggregates

**Mathematical expression**

$$
D_\infty=\max_i d_i,\quad E_\infty=\max_i e_i,\quad D_1=\frac1N\sum_i d_i
$$

**Meaning**

Summarize output error.

**Symbols**

N is number of elements, d and e are V01.

**Implementation**

Empty matching arrays report all three metrics as zero. No root mean square error is computed by this comparator.

**Source location**

backend/app/engine/verification/comparator.py:33-57

**Example**

For d=(0,0.2), maximum is 0.2 and mean is 0.1.

**Implementation status**

Implemented locally.

### V03 — Tolerance and correctness gate

**Mathematical expression**

$$
\forall i:\ d_i\le a+r|R_i|
$$

**Meaning**

Accept elementwise error within mixed tolerance.

**Symbols**

a=atol, r=rtol, R is reference; d is absolute error.

**Implementation**

Shapes must match; candidate NaN or infinity rejects. Nonempty outputs also require dtype_ok. Real outputs must be floating and in expected dtype or float32/64; complex outputs require complex dtype. Matching empty arrays pass before dtype gate. Reference finiteness is not independently checked.

**Source location**

backend/app/engine/verification/tolerance.py:4-6; backend/app/engine/verification/comparator.py:20-57

**Example**

At a=0.01,r=0.1,R=2, errors up to 0.21 pass.

**Implementation status**

Implemented locally.

### V04 — Repeatability check

**Mathematical expression**

$$
S=(\mathrm{shape}_1=\mathrm{shape}_2)\land(\mathrm{dtype}_1=\mathrm{dtype}_2)\land\mathrm{array\_equal}(y_1,y_2)
$$

**Meaning**

Check two executions for consistent output.

**Symbols**

y1 and y2 are outputs from the same input.

**Implementation**

Sandbox compares shape, dtype and array equality with equal_nan=True. This is independent of the numerical oracle and does not prove determinism for all inputs.

**Source location**

backend/app/engine/sandbox.py:116-150

**Example**

Two identical arrays containing NaN can be repeatable but fail V03.

**Implementation status**

Implemented locally.

### V05 — Reference oracles

**Mathematical expression**

$$
R=f_{\rm oracle}(X)
$$

**Meaning**

Compute expected outputs for candidate checks.

**Symbols**

X is the input; R is the trusted reference.

**Implementation**

Sandbox uses NumPy dot, matmul, sum, cumsum, fft, convolve same, centered difference and population layer normalization; sparse uses matrix multiplication. These are compiled library operations where applicable, distinct from baseline source.

**Source location**

backend/app/engine/sandbox.py:85-114

**Example**

np.cumsum([2,3]) gives [2,5].

**Implementation status**

Implemented locally.

### V06 — Suite gate

**Mathematical expression**

$$
P_{\rm publish}=P_{\rm base}\land P_{\rm candidate}\land P_{\rm repeat}\land P_{\rm execution}
$$

**Meaning**

Distinguish candidate verification from publication of performance metrics.

**Symbols**

P terms indicate baseline oracle match, candidate oracle match, repeatability and successful workers.

**Implementation**

Candidate agreement and repeatability determine the case verification result, subject to worker execution. Baseline agreement is separately required for publishing case speedup. A baseline mismatch alone can leave the candidate verification status passing while withholding speedup. The default sparse suite adds deterministic cases to the primary case. Publication also requires the overall run to succeed.

**Source location**

backend/app/engine/runner.py:197-225; backend/app/engine/runner.py:450-494

**Example**

A baseline mismatch can suppress speedup even when the candidate passes.

**Implementation status**

Implemented locally.

## 6. Performance and benchmarking formulas

The primary measurement is elapsed wall time around the function call, with tracemalloc enabled during measured samples. The worker separately performs two calls for consistency and excludes warmups. The reference worker is not the timed baseline. Peak RSS includes the process high-water mark; tracemalloc tracks Python allocations and is not a complete native-memory measure. The older core engine times a Python CSR accumulator against SciPy CSR multiplication, using a dense NumPy oracle. It is a separate code path with different pass and timeout behavior.

### P01 — Elapsed wall time

**Mathematical expression**

$$
t=t_{\rm end}-t_{\rm start}
$$

**Meaning**

Measure execution latency.

**Symbols**

Times are monotonic performance-counter readings in seconds.

**Implementation**

Sandbox times samples using perf_counter after warmups. Tracemalloc is active during timing, which adds overhead.

**Source location**

backend/app/engine/sandbox.py:150-175

**Example**

A counter difference of 0.004 is 4 ms.

**Implementation status**

Implemented locally.

### P02 — Latency summaries

**Mathematical expression**

$$
\bar t=\frac1n\sum_i t_i,\quad m=\operatorname{median}(t),\quad s=\sqrt{\frac{\sum_i(t_i-\bar t)^2}{n-1}}
$$

**Meaning**

Summarize measured samples.

**Symbols**

n is sample count; s is sample standard deviation for n>1.

**Implementation**

Uses statistics.fmean, median and stdev; s=0 for one sample and null summaries for no samples.

**Source location**

backend/app/engine/benchmarking/statistics.py:6-38

**Example**

For (1,2,3) ms, mean and median are 2 ms and s=1 ms.

**Implementation status**

Implemented locally.

### P03 — Benchmark instability

**Mathematical expression**

$$
u=(n\ge3)\land(b>0)\land(s/b>0.5),\quad b=|m|\text{ if }m\ne0\text{ else }|\bar t|
$$

**Meaning**

Flag high relative variation.

**Symbols**

m, mean and s are P02.

**Implementation**

The statistics summary uses a strict threshold of 0.5. This differs from candidate intelligence stability ratings.

**Source location**

backend/app/engine/benchmarking/statistics.py:6-38

**Example**

Three samples with s/b=0.6 are unstable.

**Implementation status**

Implemented locally.

### P04 — Speedup

**Mathematical expression**

$$
S=t_b/t_c
$$

**Meaning**

Compare baseline and candidate median latency.

**Symbols**

t_b and t_c are baseline and candidate medians.

**Implementation**

Returns null for missing/nonfinite values or candidate median ≤0. A finite baseline is not explicitly required to be positive.

**Source location**

backend/app/engine/benchmarking/statistics.py:41-48

**Example**

10 ms / 5 ms = 2×.

**Implementation status**

Implemented locally.

### P05 — Runtime reduction

**Mathematical expression**

$$
R=100(t_b-t_c)/t_b
$$

**Meaning**

Express latency change as percentage of baseline.

**Symbols**

t_b,t_c are median times in the same units.

**Implementation**

Returns null for missing/nonfinite values or baseline ≤0. Negative values indicate a slowdown. The same helper is used for RSS reduction in persisted metrics.

**Source location**

backend/app/engine/benchmarking/statistics.py:50-58; backend/app/services/runs.py:348-440

**Example**

10 ms to 5 ms yields 50%.

**Implementation status**

Implemented locally.

### P06 — Memory units

**Mathematical expression**

$$
b_{\rm RSS}=1024\,r\quad\text{on Linux}
$$

**Meaning**

Convert peak resident-set size to bytes.

**Symbols**

r is ru_maxrss; b is bytes.

**Implementation**

Linux reports KiB, macOS reports bytes. Peak RSS and tracemalloc allocations measure different things.

**Source location**

backend/app/engine/benchmarking/memory.py:6-10; backend/app/engine/sandbox.py:150-175

**Example**

Linux ru_maxrss=1024 becomes 1 MiB.

**Implementation status**

Implemented locally.

### P07 — Candidate variability

**Mathematical expression**

$$
CV=\begin{cases}s/\bar t&\bar t>0\\0&\bar t=0\end{cases},\quad IQR=Q_3-Q_1
$$

**Meaning**

Rate spread of measured candidate samples.

**Symbols**

s is sample standard deviation; quartiles are medians of lower and upper halves, excluding the middle for odd counts.

**Implementation**

Filters nonfinite and negative samples. Fewer than two gives insufficient_samples. CV <0.05 is stable, <0.15 moderate, otherwise noisy. CV is rounded to four decimals after rating.

**Source location**

backend/app/ai/candidate_intelligence.py:44-82

**Example**

(1,1,1) has CV=0 and IQR=0.

**Implementation status**

Implemented locally.

### P08 — History usage aggregation

**Mathematical expression**

$$
W=\sum_{\text{runs}}\sum_{\text{samples}}(t_b+t_c)
$$

**Meaning**

Aggregate benchmark time by time window.

**Symbols**

Samples denote recorded baseline and candidate wall times in seconds.

**Implementation**

History groups by UTC date for 7, 30 or 90 day windows. The usage field described as CPU seconds sums elapsed sample times, not measured CPU time.

**Source location**

backend/app/services/history.py:129-175

**Example**

Two samples of 1 s and 2 s contribute 3 s.

**Implementation status**

Implemented locally.

### P09 — Scaling experiment

**Mathematical expression**

$$
(M,K,N)=(n,n,n)
$$

**Meaning**

Generate square workloads at selected sizes.

**Symbols**

n is a requested dimension.

**Implementation**

Scaling sorts unique sizes, bounds them to 1…512, uses one warmup and three samples without the full suite; density defaults to 0.25 when falsy.

**Source location**

backend/app/services/runs.py:460-513

**Example**

n=16 produces 16×16 matrix dimensions.

**Implementation status**

Implemented locally.

### P10 — Throughput reference

**Mathematical expression**

$$
Q=N/t
$$

**Meaning**

Conventional throughput is work per unit time.

**Symbols**

N is a chosen amount of work, t elapsed time.

**Implementation**

No general throughput metric is produced by the main benchmark statistics. Work units would need a definition per operator.

**Source location**

backend/app/engine/benchmarking/statistics.py:6-58

**Example**

100 elements in 2 s would be 50 elements/s, if measured.

**Implementation status**

Not implemented.

## 7. Candidate ranking mathematics

The winner is chosen by a sequential eligibility filter and lexicographic sort. The diversity score is a batch diagnostic and is not the winner objective. Strategy labels are ordered AST heuristics. A label can be triggered by an identifier or attribute without the corresponding algorithm being executed. Several operator branches accept any nonempty strategy claim without checking it. Syntax and signature checks are not numerical verification.

The ordered strategy checks in R04 use the following signals. Each row lists the principal checks in precedence order, followed by a custom fallback where no check matches.

| Operator | Principal AST signals |
|---|---|
| Dot product | Compensated or blocked identifiers, matrix multiplication or dot with no loops, vectorized sum, built-in sum, scalar loop |
| Layer normalization | Welford or M2 identifiers, float64, inverse standard deviation, scalar loop, centered identifiers, NumPy mean or variance |
| Blocked GEMM | Block or tile identifiers, contiguous copy, matrix multiplication without loops, nested allocation loop, allocation |
| Tree reduction | Compensation identifiers, pairwise or tree identifiers, NumPy reduction without loops, scalar loop |
| Prefix scan | Cumulative sum without loops, block identifiers, scalar loop |
| FIR | Convolve without loops, FFT calls, nested loops, sliding window or dot |
| Finite difference | Loop, allocation or subtraction, vectorized slice fallback |
| Sparse GEMM | Direct matrix multiplication, blocking, CSR access with vectorized accumulation, CSR traversal, vectorized operations, nested loops, allocation |

These signals are syntactic. Attribute names or identifiers can produce false positives.

### R01 — Winner selection

**Mathematical expression**

$$
c^*=\arg\min_{c\in E}(\operatorname{median}(t_c),D_{\infty,c})
$$

**Meaning**

Choose a verified candidate by lexicographic performance.

**Symbols**

E contains succeeded, passed candidates with a median; D∞ is maximum absolute error.

**Implementation**

Sorts by float(median or infinity), then max absolute error or infinity for missing values. A zero median is therefore treated as infinity. Stable sorting preserves input order for ties. No weighted score selects the winner.

**Source location**

backend/app/services/candidates.py:171-191; backend/app/services/candidates.py:295-453

**Example**

A 2 ms passing candidate ranks ahead of a 3 ms passing candidate.

**Implementation status**

Implemented locally.

### R02 — AST similarity

**Mathematical expression**

$$
J(A,B)=\frac{\sum_g\min(A_g,B_g)}{\sum_g\max(A_g,B_g)}
$$

**Meaning**

Compare multisets of AST parent–child node types.

**Symbols**

A_g and B_g count structural bigrams g.

**Implementation**

Returns zero for two empty multisets and rounds the ratio to four decimals. Similarity ≥0.90 flags a near duplicate by default.

**Source location**

backend/app/ai/candidate_diversity.py:27-50; backend/app/ai/candidate_diversity.py:53-99

**Example**

Counts (2,1) and (1,1) give 2/3 ≈ 0.6667.

**Implementation status**

Implemented locally.

### R03 — Diversity score

**Mathematical expression**

$$
D=0.6(1-\bar J)+0.4\min(k/n,1)
$$

**Meaning**

Summarize structural and strategy diversity.

**Symbols**

J̄ is mean pairwise similarity, k distinct strategy categories, n valid unique candidates.

**Implementation**

Score is zero for n≤1. Pairwise mean and final score are rounded to four decimals. This diagnostic is separate from winner selection.

**Source location**

backend/app/ai/candidate_diversity.py:53-99

**Example**

For mean similarity 0.5 and k/n=0.5, D=0.5.

**Implementation status**

Implemented locally.

### R04 — Strategy classification

**Mathematical expression**

$$
\mathrm{category}=f_{\rm AST}(\mathrm{source},\mathrm{operator})
$$

**Meaning**

Assign a heuristic strategy label.

**Symbols**

f_AST denotes ordered, operator-specific checks.

**Implementation**

Checks AST syntax patterns and sometimes hints. First match wins; labels and claim flags do not establish mathematical equivalence or speed. There is no numerical objective for this classification.

**Source location**

backend/app/ai/strategy_taxonomy.py:252-307; backend/app/ai/strategy_taxonomy.py:309-550

**Example**

A recognized pattern can receive a category even if its output is wrong.

**Implementation status**

Implemented locally.

### R05 — Static complexity heuristic

**Mathematical expression**

$$
d=\max_{\pi}\#\{\text{loop nodes on AST path }\pi\}
$$

**Meaning**

Estimate syntactic loop nesting.

**Symbols**

π is an AST traversal path, d the maximum depth.

**Implementation**

Static analyzer derives labels from loop structure and selected patterns. Its complexity labels are heuristics, not formal bounds. Supported operator checks cover a subset of generation capabilities.

**Source location**

backend/app/ai/static_analyzer.py:70-76; backend/app/ai/static_analyzer.py:96-150; backend/app/ai/static_analyzer.py:185-249

**Example**

Two nested loops suggest depth 2 even if their bounds are constant.

**Implementation status**

Implemented locally.

### R06 — Source diff counts

**Mathematical expression**

$$
A=\#\{+\text{ lines}\},\quad D=\#\{-\text{ lines}\}
$$

**Meaning**

Count changed lines in a unified diff.

**Symbols**

A and D exclude diff file headers.

**Implementation**

Uses difflib.unified_diff; absent baseline returns zero counts.

**Source location**

backend/app/ai/candidate_intelligence.py:86-96

**Example**

Replacing one line normally adds one and removes one.

**Implementation status**

Implemented locally.

## 8. Computational complexity analysis

The bounds below are derived from source structure under unit-cost scalar arithmetic and ordinary array indexing. Work is serial operation count, and auxiliary space excludes returned output and input storage. Dense dimensions are M×K and K×N. Input conversions can add storage. Parallel work and span are discussed only for hypothetical alternatives. No benchmark here establishes an asymptotic bound for an arbitrary generated candidate.

### C01 — Dot product complexity

**Mathematical expression**

$$
T=O(n),\quad W=O(n),\quad S_{\rm aux}=O(1)
$$

**Meaning**

Source-derived upper bounds for the baseline.

**Symbols**

T is serial time, W work, S_aux excludes output. Variables follow the associated operator; z denotes stored entries.

**Implementation**

Sequential scalar loop; a compiled dot can have the same order. Bounds follow loop counts and temporary array sizes; not measured speedups.

**Source location**

backend/app/engine/operators/dot_product.py:3-8

**Example**

Doubling n doubles linear work, while quadratic work grows fourfold.

**Implementation status**

Theoretical reference only (derived from the cited source).

### C02 — Dense GEMM complexity

**Mathematical expression**

$$
T=O(MKN),\quad W=O(MKN),\quad S_{\rm aux}=O(N)
$$

**Meaning**

Source-derived upper bounds for the baseline.

**Symbols**

T is serial time, W work, S_aux excludes output. Variables follow the associated operator; z denotes stored entries.

**Implementation**

Row-vector updates allocate temporary rows of length N; baseline auxiliary space is O(N), excluding output. Compiled GEMM may improve constants; no tiled candidate bound is fixed. Bounds follow loop counts and temporary array sizes; not measured speedups.

**Source location**

backend/app/engine/operators/dense_matmul.py:3-11

**Example**

Doubling n doubles linear work, while quadratic work grows fourfold.

**Implementation status**

Theoretical reference only (derived from the cited source).

### C03 — Sparse GEMM complexity

**Mathematical expression**

$$
T=O(MN+z_A N+z_{B,{vis}}),\quad W=O(MN+z_A N+z_{B,{vis}}),\quad S_{\rm aux}=O(N)
$$

**Meaning**

Source-derived upper bounds for the baseline.

**Symbols**

T is serial time, W work, S_aux excludes output. Variables follow the associated operator; z denotes stored entries.

**Implementation**

z_A is stored left entries; z_B,vis sums right-row stored entries over visits. Baseline allocates dense output and dense row temporaries. CSR conversion and input storage are additional. A specialized sparse algorithm depends on output representation and sparsity. Bounds follow loop counts and temporary array sizes; not measured speedups.

**Source location**

backend/app/engine/operators/sparse_matmul.py:3-17

**Example**

Doubling n doubles linear work, while quadratic work grows fourfold.

**Implementation status**

Theoretical reference only (derived from the cited source).

### C04 — Layer normalization complexity

**Mathematical expression**

$$
T=O(n),\quad W=O(n),\quad S_{\rm aux}=O(1)
$$

**Meaning**

Source-derived upper bounds for the baseline.

**Symbols**

T is serial time, W work, S_aux excludes output. Variables follow the associated operator; z denotes stored entries.

**Implementation**

Three passes plus output; no affine transform. A vectorized implementation can retain linear order. Bounds follow loop counts and temporary array sizes; not measured speedups.

**Source location**

backend/app/engine/operators/layer_norm.py:3-29

**Example**

Doubling n doubles linear work, while quadratic work grows fourfold.

**Implementation status**

Theoretical reference only (derived from the cited source).

### C05 — Reduction complexity

**Mathematical expression**

$$
T=O(n),\quad W=O(n),\quad S_{\rm aux}=O(1)
$$

**Meaning**

Source-derived upper bounds for the baseline.

**Symbols**

T is serial time, W work, S_aux excludes output. Variables follow the associated operator; z denotes stored entries.

**Implementation**

Baseline scalar sum is linear time and constant auxiliary space. A balanced parallel tree has O(n) work, O(log n) span and potentially O(n) storage, conditional on its implementation. Bounds follow loop counts and temporary array sizes; not measured speedups.

**Source location**

backend/app/engine/operators/tree_reduction.py:3-8

**Example**

Doubling n doubles linear work, while quadratic work grows fourfold.

**Implementation status**

Theoretical reference only (derived from the cited source).

### C06 — Prefix scan complexity

**Mathematical expression**

$$
T=O(n),\quad W=O(n),\quad S_{\rm aux}=O(1)
$$

**Meaning**

Source-derived upper bounds for the baseline.

**Symbols**

T is serial time, W work, S_aux excludes output. Variables follow the associated operator; z denotes stored entries.

**Implementation**

Sequential running sum uses constant accumulator space plus output. A work-efficient parallel scan can have O(n) work and O(log n) span with O(n) temporary storage; no such baseline is implemented. Bounds follow loop counts and temporary array sizes; not measured speedups.

**Source location**

backend/app/engine/operators/prefix_scan.py:3-10

**Example**

Doubling n doubles linear work, while quadratic work grows fourfold.

**Implementation status**

Theoretical reference only (derived from the cited source).

### C07 — FIR complexity

**Mathematical expression**

$$
T=O(Lk),\quad W=O(Lk),\quad S_{\rm aux}=O(1)
$$

**Meaning**

Source-derived upper bounds for the baseline.

**Symbols**

T is serial time, W work, S_aux excludes output. Variables follow the associated operator; z denotes stored entries.

**Implementation**

L=max(n,k). Baseline visits every output/kernel pair, including out-of-range checks. Faster convolution depends on the candidate and its padding strategy. Bounds follow loop counts and temporary array sizes; not measured speedups.

**Source location**

backend/app/engine/operators/fir_convolution.py:3-18

**Example**

Doubling n doubles linear work, while quadratic work grows fourfold.

**Implementation status**

Theoretical reference only (derived from the cited source).

### C08 — Finite difference complexity

**Mathematical expression**

$$
T=O(n),\quad W=O(n),\quad S_{\rm aux}=O(1)
$$

**Meaning**

Source-derived upper bounds for the baseline.

**Symbols**

T is serial time, W work, S_aux excludes output. Variables follow the associated operator; z denotes stored entries.

**Implementation**

One pass over interior points; output has max(n−2,0) entries. Vectorized slicing has linear work and may allocate linear temporaries. Bounds follow loop counts and temporary array sizes; not measured speedups.

**Source location**

backend/app/engine/operators/finite_difference.py:3-9

**Example**

Doubling n doubles linear work, while quadratic work grows fourfold.

**Implementation status**

Theoretical reference only (derived from the cited source).

### C09 — DFT baseline complexity

**Mathematical expression**

$$
T=O(n^2),\quad W=O(n^2),\quad S_{\rm aux}=O(n^2)
$$

**Meaning**

Source-derived upper bounds for the baseline.

**Symbols**

T is serial time, W work, S_aux excludes output. Variables follow the associated operator; z denotes stored entries.

**Implementation**

Dense exponential matrix uses quadratic auxiliary storage. An actual FFT can use O(n log n) work, but the named baseline is a dense DFT. Bounds follow loop counts and temporary array sizes; not measured speedups.

**Source location**

backend/app/engine/operators/radix4_fft.py:3-9

**Example**

Doubling n doubles linear work, while quadratic work grows fourfold.

**Implementation status**

Theoretical reference only (derived from the cited source).

## 9. Sandbox and resource mathematics

Limits are applied in a child pre-exec hook using POSIX resource limits. The parent also enforces a wall timeout by killing the process group. A cap may be lowered by the existing hard limit or fail to apply; the worker records the result. Linux bubblewrap provides namespaces when available, macOS uses sandbox-exec with network and selected secret-file denials, and auto mode may fall back to a process guard. Required mode rejects unavailable isolation at startup. render.yaml selects required. Availability detection alone does not prove that a container permits namespace creation. No process-count rlimit is set. Thread environment variables request one thread for common numerical libraries.

### S01 — CPU and wall limits

**Mathematical expression**

$$
t_{\rm CPU}=\max(1,\operatorname{int}(T)+1),\quad t_{\rm wall}=T
$$

**Meaning**

Bound worker execution.

**Symbols**

T is requested timeout in seconds.

**Implementation**

Child receives RLIMIT_CPU; parent waits T seconds and kills the process group on timeout. CPU time and wall time differ.

**Source location**

backend/app/engine/sandbox.py:508-530

**Example**

T=2.5 gives a 3 s CPU soft cap and 2.5 s wall timeout.

**Implementation status**

Implemented locally.

### S02 — Resource caps

**Mathematical expression**

$$
L_{\rm AS}=M,\quad L_{\rm FS}=32\cdot1024^2,\quad L_{\rm NOFILE}=256
$$

**Meaning**

Set address-space, file-size and descriptor limits.

**Symbols**

M is requested bytes; FS is per-file size in bytes.

**Implementation**

The child pre-exec hook sets soft limits capped by existing hard limits and records results. Failures are reported as unapplied. No RLIMIT_NPROC is set. AS is virtual address space, not peak RSS.

**Source location**

backend/app/engine/sandbox.py:215-249; backend/app/engine/sandbox.py:493-499

**Example**

32 MiB = 33,554,432 bytes.

**Implementation status**

Implemented locally.

### S03 — Output cap

**Mathematical expression**

$$
\operatorname{truncate}(s)=s_{0:16384}\mathbin{+\!\!+}\text{marker}\quad (|s|>16384)
$$

**Meaning**

Limit returned text.

**Symbols**

|s| is character count; ++ denotes concatenation.

**Implementation**

Reads capped output and appends a truncation marker when needed. This is distinct from the file-size resource cap.

**Source location**

backend/app/engine/sandbox.py:338-340; backend/app/engine/sandbox.py:450-453; backend/app/engine/sandbox.py:533-555

**Example**

A 20,000-character output is shortened.

**Implementation status**

Implemented locally.

### S04 — Retry backoff

**Mathematical expression**

$$
d_j=0.4\,2^j+0.05U,\quad U\sim\mathcal U[0,1)
$$

**Meaning**

Delay before retrying transient provider failures.

**Symbols**

j starts at zero; U is random.random().

**Implementation**

Default three attempts; retries timeouts, 429 and 5xx. Other HTTP errors fail immediately. Jitter is added before doubling the base delay.

**Source location**

backend/app/ai/error_handler.py:9-36

**Example**

First retry waits at least 0.4 s and less than 0.45 s.

**Implementation status**

Implemented locally.

### S05 — Token and request limits

**Mathematical expression**

$$
1\le n_{\rm client}\le10,\quad n_{\rm API}=5,\quad m_{\rm client}\le8192
$$

**Meaning**

Bound provider request size.

**Symbols**

n is choice count and m token limit.

**Implementation**

Client validates ranges; the public request fixes five candidates and constrains max_tokens to 64…8192. Token limits are provider parameters.

**Source location**

backend/app/ai/agnes_client.py:10-17; backend/app/ai/schemas.py:59-68

**Example**

Five requested choices can require multiple calls.

**Implementation status**

Configuration only.

### S06 — Runner bounds and defaults

**Mathematical expression**

$$
d\le512,\quad a,r\ge0,\quad (a,r)_{\rm default}=(10^{-6},0)
$$

**Meaning**

Constrain numerical experiments.

**Symbols**

d is a dimension, a/r are absolute/relative tolerances.

**Implementation**

Runner validates dimensions and tolerance. Default warmup 1, samples 3, timeout 30 s and memory 2 GiB; configuration also sets upper limits.

**Source location**

backend/app/engine/runner.py:19-25; backend/app/engine/runner.py:96-120; backend/app/engine/runner.py:269-286

**Example**

A dimension of 513 exceeds the configured maximum.

**Implementation status**

Configuration only.

## 10. Mathematical assumptions, tests and interfaces

This section includes test-only calculations, UI presentation and additional implementation boundaries. Test tolerances are not the production defaults. Display percentages and decorative fields do not feed verification or ranking.

### T01 — Random sparse input density

**Mathematical expression**

$$
k=\min(N,\max(1,\operatorname{round}(N\rho)))\quad(\rho>0)
$$

**Meaning**

Choose stored entries per generated row.

**Symbols**

N is columns, ρ requested density, k number of entries.

**Implementation**

The test-case generator samples columns without replacement and generates normal values. Nonpositive density uses the empty case. Actual density is k/N, subject to rounding.

**Source location**

backend/app/engine/verification/test_cases.py:48-56

**Example**

N=10, ρ=0.25 gives round(2.5)=2 under Python rounding.

**Implementation status**

Implemented locally.

### T02 — Deterministic suite seeds

**Mathematical expression**

$$
s_j=s+\delta_j,\quad\delta_j\in\{3,5,9,13,17\}
$$

**Meaning**

Construct reproducible edge cases.

**Symbols**

s is base seed; δ is a case-specific offset.

**Implementation**

Suite uses seeded NumPy generators and fixed edge inputs including zeros, near-zero and large values. These offsets are test construction, not random probability estimates.

**Source location**

backend/app/engine/verification/test_cases.py:92-169

**Example**

Base seed 10 with offset 3 gives seed 13.

**Implementation status**

Implemented locally.

### T03 — FIR oracle tolerance

**Mathematical expression**

$$
|y_i-r_i|\le a+r|r_i|
$$

**Meaning**

Check FIR baseline against NumPy convolution in tests.

**Symbols**

a,r are test tolerances; y is baseline and r_i oracle value.

**Implementation**

Tests cover short signals and odd/even kernels, including kernels longer than signals. Float64 checks use 1e-12 tolerance, float32 checks 1e-5.

**Source location**

backend/tests/test_fir_convolution.py:14-27; backend/tests/test_fir_convolution.py:40-63

**Example**

An error of 10⁻⁷ is below a 10⁻⁵ absolute tolerance.

**Implementation status**

Implemented locally.

### T04 — FIR test seed

**Mathematical expression**

$$
s=1000+31n+k
$$

**Meaning**

Seed parameterized FIR test inputs.

**Symbols**

n is signal length, k kernel length.

**Implementation**

The test creates a PCG64 generator for each shape pair and compares to NumPy same convolution, including impulses at both boundaries.

**Source location**

backend/tests/test_fir_convolution.py:14-43

**Example**

n=2,k=3 gives seed 1065.

**Implementation status**

Implemented locally.

### T05 — Provider fallback test counts

**Mathematical expression**

$$
N_{\rm calls}=1+(n-g)
$$

**Meaning**

Check partial-response fallback in a mock test.

**Symbols**

n is requested choices, g is positive partial response count.

**Implementation**

Mock tests expect one probe plus three singles for g=2,n=5; rejection of n expects one probe plus five singles. These tests do not verify live provider internals.

**Source location**

backend/tests/test_nucleus_sampling_audit.py:130-198

**Example**

n=5,g=2 gives 4 calls.

**Implementation status**

Implemented locally.

### T06 — Legacy extra-case scaling

**Mathematical expression**

$$
\rho_{\rm sparse}=\min(\rho,0.01),\quad A'=10^{-8}A,\quad B'=10^{-8}B
$$

**Meaning**

Build sparse and near-zero stress cases.

**Symbols**

ρ is configured density; A,B are generated matrices.

**Implementation**

The legacy engine uses seed offsets 11,17,23,29 for diagonal, sparse, single-nonzero and scaled cases. Scaling both operands changes the product by 10⁻¹⁶ in exact arithmetic.

**Source location**

backend/app/core/engine.py:160-189; backend/app/core/sparse_gemm.py:69-75

**Example**

If A=B=[1], the scaled product is 10⁻¹⁶.

**Implementation status**

Implemented locally.

### U01 — Extension workload validation

**Mathematical expression**

$$
1\le M,K,N\le512,\quad 0<\rho\le1,\quad 0<a\le1,\quad 0\le s\le2147483647
$$

**Meaning**

Validate UI workload fields.

**Symbols**

M,K,N are integer dimensions, ρ density, a tolerance, s integer seed.

**Implementation**

Extension requires density for sparse GEMM and validates it when supplied for other operators. The UI has its own restrictions.

**Source location**

vscode-operatorlab/src/workflow.ts:128-160

**Example**

A zero density is rejected in the extension.

**Implementation status**

Configuration only.

### U02 — Extension performance labels

**Mathematical expression**

$$
\ell(S)=\begin{cases}\text{faster}&S\ge1.05\\\text{slower}&S\le0.95\\\text{no meaningful improvement}&\text{otherwise}\end{cases}
$$

**Meaning**

Label a verified benchmark.

**Symbols**

S is finite speedup.

**Implementation**

Requires a nonfailed run and passing verification before applying thresholds. Missing speedup yields unavailable.

**Source location**

vscode-operatorlab/src/workflow.ts:204-215

**Example**

S=1.04 receives no meaningful improvement.

**Implementation status**

Implemented locally.

### U03 — Dashboard chart scaling

**Mathematical expression**

$$
p=\max(12,\operatorname{round}(100v/v_{\max}))
$$

**Meaning**

Scale comparison chart marks.

**Symbols**

v is a displayed metric, vmax is the maximum of the two values and 10⁻¹²; p is percentage height.

**Implementation**

The comparison chart guards its maximum by 10⁻¹² and draws at least 12%. Visual scaling does not alter recorded timings. The scaling sweep uses an 8% minimum.

**Source location**

src/live-panels.tsx:903-907

**Example**

A half-scale value draws at 50%.

**Implementation status**

Implemented locally.

### U04 — Decorative field

**Mathematical expression**

$$
f=0.5+0.25\sin(0.38x+0.17y)+0.25\cos(0.29y-0.23x),\quad q=\min(3,\lfloor4(0.62u+0.38f)\rfloor)
$$

**Meaning**

Generate decorative pixel tones.

**Symbols**

x,y are grid coordinates, u a deterministic hash-derived value, q tone index.

**Implementation**

App builds a circular grid mask and mixes a trigonometric field with a pseudo-random hash. This is presentation geometry.

**Source location**

src/App.tsx:13-24

**Example**

At x=y=0, f=0.75.

**Implementation status**

Implemented locally.

### U05 — Smooth noise interpolation

**Mathematical expression**

$$
u(t)=t^2(3-2t),\quad f=a+(b-a)u_x+(c-a)u_y+(a-b-c+d)u_xu_y
$$

**Meaning**

Interpolate a two-dimensional hash field.

**Symbols**

a,b,c,d are corner hashes; ux,uy are smoothed fractional coordinates.

**Implementation**

PixelField uses integer hashing, smoothstep and bilinear interpolation.

**Source location**

src/PixelField.tsx:12-35

**Example**

At zero fractions, f=a.

**Implementation status**

Implemented locally.

### U06 — Pixel field intensity

**Mathematical expression**

$$
\begin{aligned}
g_j&=e^{-\|p-c_j\|^2/r_j^2},\quad g_{\rm cursor}=e^{-\|p-c\|^2/r_c^2}h,\\
s&=(0.4\sum_j g_j+0.1g)w+0.68g_{\rm cursor},\\
\alpha&=\operatorname{clamp}(40(s-1.2b)+6d,0,36).
\end{aligned}
$$

**Meaning**

Shape a decorative dithered field.

**Symbols**

p is pixel position, c_j and r_j are blob centers and radii, c and r_c are cursor center and radius, h is cursor strength, g is grain, w is focal weight, b is the Bayer threshold, d is the conditional dash strength.

**Implementation**

Grain mixes noise at weights 0.62 and 0.38, with second frequency 2.2 and offsets 9 and 3. Hero focal weight is 0.48 + 0.52 min(1, distance), where distance uses normalized offsets 0.38 and 0.32 about (0.5,0.43). Band weight is 1. Cursor radius is 0.13 times the larger canvas dimension; strength is min(1, 0.55 + 1.3 hypot(cx,cy)) when a pointer is present. Blob radius is 0.64 times blob.r times the larger dimension. Dashes require row mod 6 equal to 1 or 3, cloud + grain > 0.5 and the scrolling column mod 32 < 9. Their strengths are 0.45 + 0.45 sin(3.1t) or 0.45 + 0.45 sin(2.3t + 1.7). The 8×8 Bayer entries are divided by 64.

**Source location**

src/PixelField.tsx:129-198

**Example**

At the blob center the Gaussian factor is 1.

**Implementation status**

Implemented locally.

### U07 — Edge coverage

**Mathematical expression**

$$
c_y=0.1+0.9\,y/\max(1,R-1)
$$

**Meaning**

Vary decorative pixel coverage by row.

**Symbols**

y is row index, R number of rows.

**Implementation**

PixelEdge compares a deterministic hash with row coverage. Device pixel ratio is capped at two.

**Source location**

src/PixelEdge.tsx:11-22; src/PixelEdge.tsx:37-52

**Example**

For R=11, the last row has coverage 1.

**Implementation status**

Implemented locally.

### U08 — Display unit conversion

**Mathematical expression**

$$
t_{\rm ms}=1000t_{\rm s},\quad m_{\rm KiB}=b/1024,\quad m_{\rm MiB}=b/1024^2
$$

**Meaning**

Format times and memory.

**Symbols**

b is bytes; t is seconds or milliseconds as subscripted.

**Implementation**

The dashboard labels binary memory units KB and MB, using powers of 1024. Display rounding is separate from stored metrics.

**Source location**

src/live-panels.tsx:12-25

**Example**

1,048,576 bytes displays as 1.00 MB.

**Implementation status**

Implemented locally.

### U09 — Chart percentages

**Mathematical expression**

$$
p=\max(p_{\min},\operatorname{round}(100v/v_{\max}))
$$

**Meaning**

Convert measured values to bar heights.

**Symbols**

vmax is the guarded maximum; p is a percentage.

**Implementation**

Scaling sweep uses a minimum of 8 and a maximum denominator guarded by 10⁻¹². Other comparison charts use a 12% minimum. Display marks can be nonzero for zero values.

**Source location**

src/live-panels.tsx:38-45; src/live-panels.tsx:903-906; src/live-panels.tsx:975-1003

**Example**

A zero value in the sweep still draws at 8%.

**Implementation status**

Implemented locally.

### L01 — Legacy benchmark selection

**Mathematical expression**

$$
S=t_{\rm baseline}/t_{\rm candidate},\quad D_\infty\le a
$$

**Meaning**

Compare the older core engine path.

**Symbols**

Times are median wall times; a is absolute tolerance.

**Implementation**

Separate legacy engine benchmarks scalar baseline and candidate with absolute-only correctness. Its timeout check occurs after a call returns. The newer worker runner has independent process timeouts and mixed tolerance.

**Source location**

backend/app/core/engine.py:60-120; backend/app/core/engine.py:124-189; backend/app/core/sparse_gemm.py:29-109

**Example**

At max error 0.01 and atol 0.001 the legacy gate fails.

**Implementation status**

Implemented locally.

### L02 — AI request duration

**Mathematical expression**

$$
d_{\rm ms}=\max(0,\operatorname{int}(1000(t_1-t_0)))
$$

**Meaning**

Report elapsed request time in milliseconds.

**Symbols**

t0,t1 are monotonic seconds.

**Implementation**

AI services use UTC datetime differences and convert elapsed seconds to integer milliseconds, clamped at zero. This is request duration, distinct from candidate execution latency.

**Source location**

backend/app/ai/analyzer.py:12-27; backend/app/ai/optimizer.py:60-79; backend/app/ai/intelligent_analyzer.py:42-58

**Example**

0.0129 seconds becomes 12 ms.

**Implementation status**

Implemented locally.

### L03 — Workload identity gate

**Mathematical expression**

$$
P=(H_{\rm verified}=H_{\rm current})\land(\mathrm{id}_{\rm verified}=\mathrm{id}_{\rm current})
$$

**Meaning**

Prevent stale verification after edits.

**Symbols**

H is source SHA-256, id identifies the experiment.

**Implementation**

Extension workflow invalidates results on workload or code changes and checks approval and verification identity. Hash equality does not prove numerical correctness.

**Source location**

vscode-operatorlab/src/workflow.ts:162-202; vscode-operatorlab/src/workflow.ts:240-283

**Example**

Changing a candidate invalidates its previous verification.

**Implementation status**

Implemented locally.

### L04 — Generation accounting

**Mathematical expression**

$$
u=\#\{c:\mathrm{valid}(c)\land\neg\mathrm{duplicate}(c)\},\quad f=\max(n-g,0)
$$

**Meaning**

Count usable and missing generated candidates.

**Symbols**

u is unique valid count, n requested, g generated, f failed count.

**Implementation**

Candidate generator tracks raw and AST hashes and statuses. Generated count can include invalid source. Batch status uses generated count rather than valid count.

**Source location**

backend/app/ai/candidate_generator.py:136-143; backend/app/ai/candidate_generator.py:222-295

**Example**

Five generated with one duplicate and one invalid leave three valid unique candidates.

**Implementation status**

Implemented locally.

### L05 — Static recommendations

**Mathematical expression**

$$
d_{\rm nested}\ge2,\quad d_{\rm high}\ge3
$$

**Meaning**

Classify syntactic loop warnings.

**Symbols**

d is maximum loop nesting depth.

**Implementation**

Static analysis warns at depth 2 and assigns high severity from depth 3. Textual complexity labels and strategy recommendations are heuristics. Suggested matrix dimensions default to 64; vector length to 256, sparse density to 0.2, atol to 1e-6.

**Source location**

backend/app/ai/static_analyzer.py:185-249

**Example**

Three nested loops trigger a high-severity loop finding.

**Implementation status**

Configuration only.

### L06 — Sparse core reference

**Mathematical expression**

$$
C=A_{\rm dense}B_{\rm dense}
$$

**Meaning**

Compute a legacy test oracle.

**Symbols**

A and B are sparse inputs converted as required by the oracle.

**Implementation**

The older core sparse GEMM provides a dense NumPy reference and a SciPy CSR comparison alongside a row-update baseline. The active worker reference uses sparse multiplication.

**Source location**

backend/app/core/sparse_gemm.py:29-109

**Example**

A sparse row (0,2) times column (3,4) gives 8.

**Implementation status**

Implemented locally.

### L07 — Benchmark case aggregation

**Mathematical expression**

$$
D_{\max}=\max_j D_{\max,j},\quad \overline D=\operatorname{mean}_j D_{\mathrm{mean},j}
$$

**Meaning**

Aggregate per-case verification metrics.

**Symbols**

j indexes cases with available metrics.

**Implementation**

Runner takes maxima of case maxima and the mean of case mean absolute errors. The latter is not a pooled element-weighted mean when case sizes differ.

**Source location**

backend/app/engine/runner.py:450-494

**Example**

Case means 1 and 3 produce 2 even if the cases have different lengths.

**Implementation status**

Implemented locally.

### L08 — Generated dense inputs

**Mathematical expression**

$$
A_{ij},B_{pj}\sim\mathcal N(0,1)
$$

**Meaning**

Generate configured dense workloads.

**Symbols**

A has shape M×K and B has shape K×N.

**Implementation**

A NumPy Generator with PCG64(seed) draws standard normals and casts to configured float32 or float64. Vector workloads draw in sequence; FIR kernel length is min(9,max(3,rows)); finite differences use max(3,rows) values.

**Source location**

backend/app/engine/verification/test_cases.py:164-169; backend/app/engine/runner.py:326-358

**Example**

For M=2,K=3,N=4 the arrays have shapes (2,3) and (3,4).

**Implementation status**

Implemented locally.

### L09 — Legacy relative error

**Mathematical expression**

$$
E_\infty=\max_i\frac{|a_i-r_i|}{\max(|r_i|,10^{-15})}
$$

**Meaning**

Report maximum relative discrepancy in the legacy engine.

**Symbols**

a is actual and r expected.

**Implementation**

Empty arrays report zero. The legacy case result uses maximum absolute error ≤ atol, without relative tolerance in the gate.

**Source location**

backend/app/core/engine.py:65-77; backend/app/core/engine.py:110-123

**Example**

A 10⁻¹⁶ error at zero reference gives relative error 0.1.

**Implementation status**

Implemented locally.

### L10 — Token expiry

**Mathematical expression**

$$
t_{\rm exp}=\operatorname{int}(t_{\rm now}+\Delta),\quad \Delta=60\cdot60\cdot12\ \text{s by default}
$$

**Meaning**

Set JWT expiry.

**Symbols**

t is UTC Unix time in seconds; Δ is configured TTL.

**Implementation**

JWT encoding and validation are delegated to PyJWT. Bcrypt hashing uses configurable rounds, default 12 with range 4…14; no local cryptographic hash algorithm is implemented.

**Source location**

backend/app/core/security.py:11-37; backend/app/config.py:12-22

**Example**

A token issued at 12:00 UTC expires at approximately 00:00 UTC the next day with default TTL.

**Implementation status**

Implemented locally.

### L11 — Memory allocation counts

**Mathematical expression**

$$
b_{\rm out}=N\cdot\operatorname{itemsize}(\mathrm{dtype})
$$

**Meaning**

Report output array size.

**Symbols**

N is array element count and itemsize is bytes per element.

**Implementation**

NumPy output.nbytes is recorded by the worker. This excludes Python objects, temporary allocations and process memory.

**Source location**

backend/app/engine/sandbox.py:164-174

**Example**

A 2×3 float64 output has 48 data bytes.

**Implementation status**

Implemented locally.

### L12 — Output source signature check

**Mathematical expression**

$$
n_{\rm required}\le n_{\rm expected}\le n_{\rm positional}
$$

**Meaning**

Check candidate callable compatibility.

**Symbols**

The bounds count required and total positional parameters; varargs can extend the upper bound.

**Implementation**

Parser checks syntax and expected function name and compatible positional arity. It does not execute code or prove behavior, and does not fully validate required keyword-only arguments.

**Source location**

backend/app/ai/response_parser.py:85-117

**Example**

A function with two required positional arguments fits a two-argument entry point.

**Implementation status**

Implemented locally.

### N01 — Blocked tile indexing

**Mathematical expression**

$$
C_{I,J}\mathrel{+}=A_{I,P}B_{P,J}
$$

**Meaning**

Illustrative tiled matrix update.

**Symbols**

I,J,P would be bounded index blocks.

**Implementation**

No fixed tile dimensions, tile loops or remainder handling exist in the dense baseline. Candidates may implement them. This equation is a reference pattern only.

**Source location**

backend/app/engine/operators/dense_matmul.py:3-11

**Example**

A tile of size 2 on a dimension of 3 would leave a final size-1 tile.

**Implementation status**

Not implemented.

### N02 — Affine layer transformation

**Mathematical expression**

$$
y_i=\gamma_i\hat x_i+\beta_i
$$

**Meaning**

Common affine layer normalization extension.

**Symbols**

γ,β would be learned scale and bias; x-hat is normalized input.

**Implementation**

Neither parameter is accepted by the baseline or used by its oracle. Do not infer affine normalization from the operator name.

**Source location**

backend/app/engine/operators/layer_norm.py:13-29; backend/app/engine/sandbox.py:94-98

**Example**

With γ=2 and β=1, a normalized value 1 would become 3 if implemented.

**Implementation status**

Not implemented.

### N03 — Parallel scan and reduction

**Mathematical expression**

$$
W=O(n),\quad D=O(\log n)
$$

**Meaning**

Possible work and span of work-efficient tree algorithms.

**Symbols**

W is work, D parallel dependency depth.

**Implementation**

The baseline reduction and scan are sequential. The displayed bounds describe suitable parallel algorithms, which are not implemented in these baseline sources.

**Source location**

backend/app/engine/operators/tree_reduction.py:3-8; backend/app/engine/operators/prefix_scan.py:3-10

**Example**

A balanced reduction of 8 values has 3 combining levels.

**Implementation status**

Not implemented.

### N04 — Variable-step derivative

**Mathematical expression**

$$
D_hx_i=(x_{i+1}-x_{i-1})/(2h)
$$

**Meaning**

Reference formula for uniformly spaced samples.

**Symbols**

h is nonzero grid spacing.

**Implementation**

The implemented stencil fixes h=1 and omits endpoints. No step parameter or higher-order stencil is exposed.

**Source location**

backend/app/engine/operators/finite_difference.py:3-9

**Example**

For h=2 the reference denominator would be 4, unlike the fixed implementation.

**Implementation status**

Not implemented.

### Assumptions and discrepancies

- Blocked GEMM is an alias for a row-update dense baseline. There is no tile size, tile boundary logic or cache model in that baseline. A candidate may supply its own tiling.
- Tree reduction and prefix scan are sequential. Pairwise order can change floating-point rounding. The name does not guarantee a balanced tree or parallel execution.
- Layer normalization uses population variance and epsilon 1e-5. Scale and bias are absent. The oracle uses NumPy reductions, whose accumulation order may differ from the scalar baseline.
- FIR same mode uses the longer input length and a crop determined by the shorter length. Even kernels require the stated floor alignment. The oracle tests cover asymmetric kernels, impulses and float32/64. Floating-point summation order can differ.
- Finite differences assume unit spacing and drop endpoints. No step size or higher-order stencil is exposed.
- The radix-4 FFT name describes a dense DFT baseline. The reference is NumPy FFT. The generation capability list excludes this operator.
- A comparison can pass with matching empty shapes despite an invalid dtype. Candidate NaN and infinity fail before tolerance evaluation; reference nonfinites are not independently rejected. Relative errors near zero depend on the denominator floor.
- The runner averages case mean errors without weighting by case size. The older core path uses an absolute-only gate and a post-call timeout check. Its results should not be treated as identical to the worker runner's results.
- A zero candidate median is converted to infinity in the ranking key. The speedup helper rejects nonpositive candidate time. No measured winner is promised for tied or unstable samples.
- The historical nucleus audit's token default differs from the current request schema. Provider token math and reproducibility remain unverified. Mock tests demonstrate request behavior only.
- Static analysis recognizes fewer executable operator names than the registry and generation capability catalog. Its complexity strings and strategy thresholds are heuristic.
- The UI's memory labels use binary divisors with KB/MB text. The history field described as CPU seconds aggregates wall-time samples.

### Components without a numerical formula

Authentication routing, project CRUD, navigation, database persistence, extension activation and most API schemas primarily route, store or validate data. Security primitives are delegated to libraries. Prompt text describes possible algorithms and constraints, but does not execute them. UI decorative fields are indexed separately from numerical evaluation. No general work-per-second throughput metric, RMSE gate, affine layer transform, fixed tile algorithm or configurable finite-difference step was found in the audited baseline and verification paths.

## 11. Complete formula index

| ID | Formula | Status |
|---|---|---|
| O01 | Dot product | Implemented locally |
| O02 | Dense matrix multiplication | Implemented locally |
| O03 | Sparse matrix multiplication | Implemented locally |
| O04 | Layer mean and variance | Implemented locally |
| O05 | Layer normalization | Implemented locally |
| O06 | Reduction | Implemented locally |
| O07 | Inclusive prefix scan | Implemented locally |
| O08 | Same-mode FIR convolution | Implemented locally |
| O09 | Central finite difference | Implemented locally |
| O10 | Discrete Fourier transform baseline | Implemented locally |
| A01 | Sampling parameters | Configuration only |
| A02 | Softmax reference | Theoretical reference only |
| A03 | Temperature reference | Theoretical reference only |
| A04 | Nucleus reference | Theoretical reference only |
| A05 | Provider sampling | Delegated to external provider |
| A06 | Candidate count and fallback | Implemented locally |
| A07 | Candidate identity | Implemented locally |
| V01 | Absolute and relative error | Implemented locally |
| V02 | Error aggregates | Implemented locally |
| V03 | Tolerance and correctness gate | Implemented locally |
| V04 | Repeatability check | Implemented locally |
| V05 | Reference oracles | Implemented locally |
| V06 | Suite gate | Implemented locally |
| P01 | Elapsed wall time | Implemented locally |
| P02 | Latency summaries | Implemented locally |
| P03 | Benchmark instability | Implemented locally |
| P04 | Speedup | Implemented locally |
| P05 | Runtime reduction | Implemented locally |
| P06 | Memory units | Implemented locally |
| P07 | Candidate variability | Implemented locally |
| P08 | History usage aggregation | Implemented locally |
| P09 | Scaling experiment | Implemented locally |
| P10 | Throughput reference | Not implemented |
| R01 | Winner selection | Implemented locally |
| R02 | AST similarity | Implemented locally |
| R03 | Diversity score | Implemented locally |
| R04 | Strategy classification | Implemented locally |
| R05 | Static complexity heuristic | Implemented locally |
| R06 | Source diff counts | Implemented locally |
| S01 | CPU and wall limits | Implemented locally |
| S02 | Resource caps | Implemented locally |
| S03 | Output cap | Implemented locally |
| S04 | Retry backoff | Implemented locally |
| S05 | Token and request limits | Configuration only |
| S06 | Runner bounds and defaults | Configuration only |
| T01 | Random sparse input density | Implemented locally |
| T02 | Deterministic suite seeds | Implemented locally |
| T03 | FIR oracle tolerance | Implemented locally |
| U01 | Extension workload validation | Configuration only |
| U02 | Extension performance labels | Implemented locally |
| U03 | Dashboard chart scaling | Implemented locally |
| U04 | Decorative field | Implemented locally |
| U05 | Smooth noise interpolation | Implemented locally |
| U06 | Pixel field intensity | Implemented locally |
| U07 | Edge coverage | Implemented locally |
| C01 | Dot product complexity | Theoretical reference only |
| C02 | Dense GEMM complexity | Theoretical reference only |
| C03 | Sparse GEMM complexity | Theoretical reference only |
| C04 | Layer normalization complexity | Theoretical reference only |
| C05 | Reduction complexity | Theoretical reference only |
| C06 | Prefix scan complexity | Theoretical reference only |
| C07 | FIR complexity | Theoretical reference only |
| C08 | Finite difference complexity | Theoretical reference only |
| C09 | DFT baseline complexity | Theoretical reference only |
| L01 | Legacy benchmark selection | Implemented locally |
| L02 | AI request duration | Implemented locally |
| L03 | Workload identity gate | Implemented locally |
| L04 | Generation accounting | Implemented locally |
| N01 | Blocked tile indexing | Not implemented |
| N02 | Affine layer transformation | Not implemented |
| N03 | Parallel scan and reduction | Not implemented |
| N04 | Variable-step derivative | Not implemented |
| L05 | Static recommendations | Configuration only |
| L06 | Sparse core reference | Implemented locally |
| L07 | Benchmark case aggregation | Implemented locally |
| L08 | Generated dense inputs | Implemented locally |
| L09 | Legacy relative error | Implemented locally |
| L10 | Token expiry | Implemented locally |
| U08 | Display unit conversion | Implemented locally |
| L11 | Memory allocation counts | Implemented locally |
| T04 | FIR test seed | Implemented locally |
| T05 | Provider fallback test counts | Implemented locally |
| T06 | Legacy extra-case scaling | Implemented locally |
| U09 | Chart percentages | Implemented locally |
| L12 | Output source signature check | Implemented locally |

### Audit totals

85 formula families are documented. The counts below are mutually exclusive and include the explicitly absent reference entries.

| Status | Count |
|---|---:|
| Implemented locally | 62 |
| Delegated to external provider | 1 |
| Configuration only | 5 |
| Theoretical reference only | 12 |
| Not implemented | 5 |

## 12. Source-code traceability

Line numbers refer to the audited commit and include blank lines. Derived bounds are explained in C01–C09. The source column for theoretical or absent features identifies the implementation boundary, not an implementation of the displayed equation. Multiple rows for an ID indicate multiple supporting locations.

| ID | Formula | Component | Source file | Line | Status |
|---|---|---|---|---|---|
| O01 | Dot product | Operator baseline | backend/app/engine/operators/dot_product.py | 3-8 | Implemented locally |
| O01 | Dot product | Worker | backend/app/engine/sandbox.py | 91-92 | Implemented locally |
| O02 | Dense matrix multiplication | Operator baseline | backend/app/engine/operators/dense_matmul.py | 3-11 | Implemented locally |
| O02 | Dense matrix multiplication | Operator baseline | backend/app/engine/operators/registry.py | 38-49 | Implemented locally |
| O03 | Sparse matrix multiplication | Operator baseline | backend/app/engine/operators/sparse_matmul.py | 3-17 | Implemented locally |
| O03 | Sparse matrix multiplication | Core | backend/app/core/sparse_gemm.py | 29-52 | Implemented locally |
| O04 | Layer mean and variance | Operator baseline | backend/app/engine/operators/layer_norm.py | 9-29 | Implemented locally |
| O05 | Layer normalization | Operator baseline | backend/app/engine/operators/layer_norm.py | 9-29 | Implemented locally |
| O05 | Layer normalization | Worker | backend/app/engine/sandbox.py | 94-98 | Implemented locally |
| O06 | Reduction | Operator baseline | backend/app/engine/operators/tree_reduction.py | 3-8 | Implemented locally |
| O07 | Inclusive prefix scan | Operator baseline | backend/app/engine/operators/prefix_scan.py | 3-10 | Implemented locally |
| O08 | Same-mode FIR convolution | Operator baseline | backend/app/engine/operators/fir_convolution.py | 3-18 | Implemented locally |
| O08 | Same-mode FIR convolution | Worker | backend/app/engine/sandbox.py | 109-110 | Implemented locally |
| O09 | Central finite difference | Operator baseline | backend/app/engine/operators/finite_difference.py | 3-9 | Implemented locally |
| O09 | Central finite difference | Worker | backend/app/engine/sandbox.py | 112-114 | Implemented locally |
| O10 | Discrete Fourier transform baseline | Operator baseline | backend/app/engine/operators/radix4_fft.py | 3-9 | Implemented locally |
| O10 | Discrete Fourier transform baseline | Operator baseline | backend/app/engine/operators/registry.py | 38-49 | Implemented locally |
| O10 | Discrete Fourier transform baseline | AI | backend/app/ai/schemas.py | 45-58 | Implemented locally |
| A01 | Sampling parameters | AI | backend/app/ai/schemas.py | 58-61 | Configuration only |
| A01 | Sampling parameters | AI | backend/app/ai/agnes_client.py | 39-63 | Configuration only |
| A01 | Sampling parameters | AI | backend/app/ai/agnes_client.py | 103-130 | Configuration only |
| A02 | Softmax reference | AI | backend/app/ai/agnes_client.py | 103-130 | Theoretical reference only |
| A03 | Temperature reference | AI | backend/app/ai/agnes_client.py | 103-130 | Theoretical reference only |
| A04 | Nucleus reference | AI | backend/app/ai/agnes_client.py | 103-130 | Theoretical reference only |
| A05 | Provider sampling | AI | backend/app/ai/agnes_client.py | 103-130 | Delegated to external provider |
| A05 | Provider sampling | AI | backend/app/ai/agnes_client.py | 142-173 | Delegated to external provider |
| A06 | Candidate count and fallback | AI | backend/app/ai/agnes_client.py | 142-173 | Implemented locally |
| A06 | Candidate count and fallback | AI | backend/app/ai/agnes_client.py | 175-256 | Implemented locally |
| A06 | Candidate count and fallback | AI | backend/app/ai/candidate_generator.py | 222-295 | Implemented locally |
| A07 | Candidate identity | AI | backend/app/ai/response_parser.py | 120-129 | Implemented locally |
| A07 | Candidate identity | AI | backend/app/ai/candidate_generator.py | 136-143 | Implemented locally |
| V01 | Absolute and relative error | Verification | backend/app/engine/verification/comparator.py | 39-51 | Implemented locally |
| V02 | Error aggregates | Verification | backend/app/engine/verification/comparator.py | 33-57 | Implemented locally |
| V03 | Tolerance and correctness gate | Verification | backend/app/engine/verification/tolerance.py | 4-6 | Implemented locally |
| V03 | Tolerance and correctness gate | Verification | backend/app/engine/verification/comparator.py | 20-57 | Implemented locally |
| V04 | Repeatability check | Worker | backend/app/engine/sandbox.py | 116-150 | Implemented locally |
| V05 | Reference oracles | Worker | backend/app/engine/sandbox.py | 85-114 | Implemented locally |
| V06 | Suite gate | Runner | backend/app/engine/runner.py | 197-225 | Implemented locally |
| V06 | Suite gate | Runner | backend/app/engine/runner.py | 450-494 | Implemented locally |
| P01 | Elapsed wall time | Worker | backend/app/engine/sandbox.py | 150-175 | Implemented locally |
| P02 | Latency summaries | Runner | backend/app/engine/benchmarking/statistics.py | 6-38 | Implemented locally |
| P03 | Benchmark instability | Runner | backend/app/engine/benchmarking/statistics.py | 6-38 | Implemented locally |
| P04 | Speedup | Runner | backend/app/engine/benchmarking/statistics.py | 41-48 | Implemented locally |
| P05 | Runtime reduction | Runner | backend/app/engine/benchmarking/statistics.py | 50-58 | Implemented locally |
| P05 | Runtime reduction | Service | backend/app/services/runs.py | 348-440 | Implemented locally |
| P06 | Memory units | Runner | backend/app/engine/benchmarking/memory.py | 6-10 | Implemented locally |
| P06 | Memory units | Worker | backend/app/engine/sandbox.py | 150-175 | Implemented locally |
| P07 | Candidate variability | AI | backend/app/ai/candidate_intelligence.py | 44-82 | Implemented locally |
| P08 | History usage aggregation | Service | backend/app/services/history.py | 129-175 | Implemented locally |
| P09 | Scaling experiment | Service | backend/app/services/runs.py | 460-513 | Implemented locally |
| P10 | Throughput reference | Runner | backend/app/engine/benchmarking/statistics.py | 6-58 | Not implemented |
| R01 | Winner selection | Service | backend/app/services/candidates.py | 171-191 | Implemented locally |
| R01 | Winner selection | Service | backend/app/services/candidates.py | 295-453 | Implemented locally |
| R02 | AST similarity | AI | backend/app/ai/candidate_diversity.py | 27-50 | Implemented locally |
| R02 | AST similarity | AI | backend/app/ai/candidate_diversity.py | 53-99 | Implemented locally |
| R03 | Diversity score | AI | backend/app/ai/candidate_diversity.py | 53-99 | Implemented locally |
| R04 | Strategy classification | AI | backend/app/ai/strategy_taxonomy.py | 252-307 | Implemented locally |
| R04 | Strategy classification | AI | backend/app/ai/strategy_taxonomy.py | 309-550 | Implemented locally |
| R05 | Static complexity heuristic | AI | backend/app/ai/static_analyzer.py | 70-76 | Implemented locally |
| R05 | Static complexity heuristic | AI | backend/app/ai/static_analyzer.py | 96-150 | Implemented locally |
| R05 | Static complexity heuristic | AI | backend/app/ai/static_analyzer.py | 185-249 | Implemented locally |
| R06 | Source diff counts | AI | backend/app/ai/candidate_intelligence.py | 86-96 | Implemented locally |
| C01 | Dot product complexity | Operator baseline | backend/app/engine/operators/dot_product.py | 3-8 | Theoretical reference only |
| C02 | Dense GEMM complexity | Operator baseline | backend/app/engine/operators/dense_matmul.py | 3-11 | Theoretical reference only |
| C03 | Sparse GEMM complexity | Operator baseline | backend/app/engine/operators/sparse_matmul.py | 3-17 | Theoretical reference only |
| C04 | Layer normalization complexity | Operator baseline | backend/app/engine/operators/layer_norm.py | 3-29 | Theoretical reference only |
| C05 | Reduction complexity | Operator baseline | backend/app/engine/operators/tree_reduction.py | 3-8 | Theoretical reference only |
| C06 | Prefix scan complexity | Operator baseline | backend/app/engine/operators/prefix_scan.py | 3-10 | Theoretical reference only |
| C07 | FIR complexity | Operator baseline | backend/app/engine/operators/fir_convolution.py | 3-18 | Theoretical reference only |
| C08 | Finite difference complexity | Operator baseline | backend/app/engine/operators/finite_difference.py | 3-9 | Theoretical reference only |
| C09 | DFT baseline complexity | Operator baseline | backend/app/engine/operators/radix4_fft.py | 3-9 | Theoretical reference only |
| S01 | CPU and wall limits | Worker | backend/app/engine/sandbox.py | 508-530 | Implemented locally |
| S02 | Resource caps | Worker | backend/app/engine/sandbox.py | 215-249 | Implemented locally |
| S02 | Resource caps | Worker | backend/app/engine/sandbox.py | 493-499 | Implemented locally |
| S03 | Output cap | Worker | backend/app/engine/sandbox.py | 338-340 | Implemented locally |
| S03 | Output cap | Worker | backend/app/engine/sandbox.py | 450-453 | Implemented locally |
| S03 | Output cap | Worker | backend/app/engine/sandbox.py | 533-555 | Implemented locally |
| S04 | Retry backoff | AI | backend/app/ai/error_handler.py | 9-36 | Implemented locally |
| S05 | Token and request limits | AI | backend/app/ai/agnes_client.py | 10-17 | Configuration only |
| S05 | Token and request limits | AI | backend/app/ai/schemas.py | 59-68 | Configuration only |
| S06 | Runner bounds and defaults | Runner | backend/app/engine/runner.py | 19-25 | Configuration only |
| S06 | Runner bounds and defaults | Runner | backend/app/engine/runner.py | 96-120 | Configuration only |
| S06 | Runner bounds and defaults | Runner | backend/app/engine/runner.py | 269-286 | Configuration only |
| T01 | Random sparse input density | Verification | backend/app/engine/verification/test_cases.py | 48-56 | Implemented locally |
| T02 | Deterministic suite seeds | Verification | backend/app/engine/verification/test_cases.py | 92-169 | Implemented locally |
| T03 | FIR oracle tolerance | Test | backend/tests/test_fir_convolution.py | 14-27 | Implemented locally |
| T03 | FIR oracle tolerance | Test | backend/tests/test_fir_convolution.py | 40-63 | Implemented locally |
| T04 | FIR test seed | Test | backend/tests/test_fir_convolution.py | 14-43 | Implemented locally |
| T05 | Provider fallback test counts | Test | backend/tests/test_nucleus_sampling_audit.py | 130-198 | Implemented locally |
| T06 | Legacy extra-case scaling | Core | backend/app/core/engine.py | 160-189 | Implemented locally |
| T06 | Legacy extra-case scaling | Core | backend/app/core/sparse_gemm.py | 69-75 | Implemented locally |
| U01 | Extension workload validation | VS Code | vscode-operatorlab/src/workflow.ts | 128-160 | Configuration only |
| U02 | Extension performance labels | VS Code | vscode-operatorlab/src/workflow.ts | 204-215 | Implemented locally |
| U03 | Dashboard chart scaling | Frontend | src/live-panels.tsx | 903-907 | Implemented locally |
| U04 | Decorative field | Frontend | src/App.tsx | 13-24 | Implemented locally |
| U05 | Smooth noise interpolation | Frontend | src/PixelField.tsx | 12-35 | Implemented locally |
| U06 | Pixel field intensity | Frontend | src/PixelField.tsx | 129-198 | Implemented locally |
| U07 | Edge coverage | Frontend | src/PixelEdge.tsx | 11-22 | Implemented locally |
| U07 | Edge coverage | Frontend | src/PixelEdge.tsx | 37-52 | Implemented locally |
| U08 | Display unit conversion | Frontend | src/live-panels.tsx | 12-25 | Implemented locally |
| U09 | Chart percentages | Frontend | src/live-panels.tsx | 38-45 | Implemented locally |
| U09 | Chart percentages | Frontend | src/live-panels.tsx | 903-906 | Implemented locally |
| U09 | Chart percentages | Frontend | src/live-panels.tsx | 975-1003 | Implemented locally |
| L01 | Legacy benchmark selection | Core | backend/app/core/engine.py | 60-120 | Implemented locally |
| L01 | Legacy benchmark selection | Core | backend/app/core/engine.py | 124-189 | Implemented locally |
| L01 | Legacy benchmark selection | Core | backend/app/core/sparse_gemm.py | 29-109 | Implemented locally |
| L02 | AI request duration | AI | backend/app/ai/analyzer.py | 12-27 | Implemented locally |
| L02 | AI request duration | AI | backend/app/ai/optimizer.py | 60-79 | Implemented locally |
| L02 | AI request duration | AI | backend/app/ai/intelligent_analyzer.py | 42-58 | Implemented locally |
| L03 | Workload identity gate | VS Code | vscode-operatorlab/src/workflow.ts | 162-202 | Implemented locally |
| L03 | Workload identity gate | VS Code | vscode-operatorlab/src/workflow.ts | 240-283 | Implemented locally |
| L04 | Generation accounting | AI | backend/app/ai/candidate_generator.py | 136-143 | Implemented locally |
| L04 | Generation accounting | AI | backend/app/ai/candidate_generator.py | 222-295 | Implemented locally |
| L05 | Static recommendations | AI | backend/app/ai/static_analyzer.py | 185-249 | Configuration only |
| L06 | Sparse core reference | Core | backend/app/core/sparse_gemm.py | 29-109 | Implemented locally |
| L07 | Benchmark case aggregation | Runner | backend/app/engine/runner.py | 450-494 | Implemented locally |
| L08 | Generated dense inputs | Verification | backend/app/engine/verification/test_cases.py | 164-169 | Implemented locally |
| L08 | Generated dense inputs | Runner | backend/app/engine/runner.py | 326-358 | Implemented locally |
| L09 | Legacy relative error | Core | backend/app/core/engine.py | 65-77 | Implemented locally |
| L09 | Legacy relative error | Core | backend/app/core/engine.py | 110-123 | Implemented locally |
| L10 | Token expiry | Core | backend/app/core/security.py | 11-37 | Implemented locally |
| L10 | Token expiry | Runner | backend/app/config.py | 12-22 | Implemented locally |
| L11 | Memory allocation counts | Worker | backend/app/engine/sandbox.py | 164-174 | Implemented locally |
| L12 | Output source signature check | AI | backend/app/ai/response_parser.py | 85-117 | Implemented locally |
| N01 | Blocked tile indexing | Operator baseline | backend/app/engine/operators/dense_matmul.py | 3-11 | Not implemented |
| N02 | Affine layer transformation | Operator baseline | backend/app/engine/operators/layer_norm.py | 13-29 | Not implemented |
| N02 | Affine layer transformation | Worker | backend/app/engine/sandbox.py | 94-98 | Not implemented |
| N03 | Parallel scan and reduction | Operator baseline | backend/app/engine/operators/tree_reduction.py | 3-8 | Not implemented |
| N03 | Parallel scan and reduction | Operator baseline | backend/app/engine/operators/prefix_scan.py | 3-10 | Not implemented |
| N04 | Variable-step derivative | Operator baseline | backend/app/engine/operators/finite_difference.py | 3-9 | Not implemented |

### Additional inspected material

The audit also consulted the operator capability catalog, prompt definitions, benchmark methodology, historical nucleus audit, deployment configuration and test suites listed below. These sources provide context and expectations. Prompts and historical reports do not override executable source.

- backend/app/core/capabilities.py
- backend/app/ai/prompt_builder.py
- backend/app/ai/strategy_taxonomy.py
- backend/app/ai/static_analyzer.py
- backend/app/engine/operators/registry.py
- backend/app/workers/jobs.py
- backend/tests/test_phase4_dot_product.py
- backend/tests/test_phase5_layer_norm.py
- backend/tests/test_phase5_reliability_security.py
- backend/tests/test_phase4_operator_coverage.py
- docs/BENCHMARK_METHODOLOGY.md
- docs/ARCHITECTURE.md
- nucleus_sampling_audit.md
- render.yaml

The traceability table lists the remaining inspected source locations. Test-only expressions are identified by their component and descriptions.


The audit cites 43 distinct source files in the traceability table and 11 additional contextual files above. These are source references, not a count of all repository files.
