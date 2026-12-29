import './benchmark-study.css'

const COLUMNS = [
  'AGNES OperatorLab',
  'ChatGPT (n=60)',
  'Claude (n=60)',
  'DeepSeek (n=48)',
  'Grok (n=48)',
]

const SUMMARY_ROWS = [
  { label: 'Correct', values: [54, 60, 60, 48, 48] },
  { label: 'Incorrect', values: [6, 0, 0, 0, 0] },
]

const ERROR_ROWS = [
  { label: 'Syntax / compilation errors', values: [3, 0, 0, 0, 0] },
  { label: 'LLM failed to generate the code', values: [3, 0, 0, 0, 0] },
  { label: 'Incorrect results (runtime / tol / shape)', values: [0, 0, 0, 0, 0] },
  { label: 'LLM failed to follow instructions', values: [0, 0, 0, 0, 0] },
]

export function BenchmarkStudySection() {
  return (
    <section className="lp-section bm-study" id="benchmarks">
      <div className="lp-container">
        <div className="bm-head">
          <div className="lp-kicker">COMPARATIVE BENCHMARK STUDY</div>
          <h2>AGNES OperatorLab vs AI Coding Assistants: A Focus on Correctness in Python</h2>
          <p className="bm-intro">
            As AI coding assistants become standard tools for scientific and numerical programming,
            an important question remains: how reliably do they optimize Python numerical kernels
            without introducing subtle errors or broken outputs? In this benchmark, we compare{' '}
            <strong>AGNES OperatorLab</strong> against ChatGPT, Claude, DeepSeek, and Grok across
            60 optimization tasks spanning eight core numerical operators.
          </p>
          <p className="bm-intro">
            Each task provides a baseline Python kernel with an explicit input/output contract,
            dtype requirement, and numerical tolerance. Every candidate implementation is executed
            in an isolated environment and verified against a trusted NumPy/SciPy reference before
            any speedup measurement is accepted.
          </p>
        </div>

        <div className="bm-table-wrap">
          <table className="bm-codee-table">
            <thead>
              <tr>
                <th className="bm-col-group" />
                <th className="bm-col-label" />
                {COLUMNS.map((col) => (
                  <th key={col}>{col}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {SUMMARY_ROWS.map((row) => (
                <tr className="bm-main-row" key={row.label}>
                  <td>{row.label}</td>
                  <td />
                  {row.values.map((val, idx) => (
                    <td className="bm-num" key={`${row.label}-${idx}`}>
                      {val}
                    </td>
                  ))}
                </tr>
              ))}
              {ERROR_ROWS.map((row) => (
                <tr className="bm-sub-row" key={row.label}>
                  <td />
                  <td className="bm-err-label">{row.label}</td>
                  {row.values.map((val, idx) => (
                    <td className="bm-num" key={`${row.label}-${idx}`}>
                      {val}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p className="bm-caption">
          * Simplified version of our benchmark table, showing correctness across the 60 tasks
          (DeepSeek and Grok evaluated on 48 tasks).
        </p>

        <div className="bm-charts-grid">
          <figure className="bm-chart-card">
            <img
              src="/benchmarks/codee_n60_correct_vs_incorrect.svg"
              alt="Correct vs Incorrect Code — Full Suite (N = 60)"
              loading="lazy"
            />
          </figure>
          <figure className="bm-chart-card">
            <img
              src="/benchmarks/codee_n60_error_types.svg"
              alt="Error Types in AI-Generated Code (N = 60)"
              loading="lazy"
            />
          </figure>
        </div>

        <div className="bm-explanation">
          <p>
            Across the full 60-task suite, <strong>AGNES OperatorLab</strong> achieved{' '}
            <strong>54/60 (90.0%)</strong> verified completions with{' '}
            <strong>0 numerical or runtime errors</strong>. Its 6 recorded failures were strictly
            generation and parsing issues &mdash; 3 syntax errors and 3 empty responses &mdash; all
            of which were caught automatically before execution and excluded from speedup reporting.
          </p>
          <p>
            ChatGPT (60/60), Claude (60/60), DeepSeek (48/48), and Grok (48/48) all achieved 100%
            correctness on their evaluated tasks, because every operator in the suite maps cleanly
            to standard NumPy or SciPy primitives. In terms of verified performance, AGNES
            OperatorLab reached a geometric mean speedup of <strong>105.83&times;</strong> &mdash;
            outperforming Claude (<strong>98.98&times;</strong>), DeepSeek (
            <strong>95.76&times;</strong>), and Grok (<strong>88.14&times;</strong>), and closely
            matching ChatGPT (<strong>106.26&times;</strong>) &mdash; while achieving the highest
            single-task speedup of <strong>3,885.5&times;</strong>.
          </p>
        </div>

        <figure className="bm-speed-card">
          <img
            src="/benchmarks/codee_n60_gm_speedup.svg"
            alt="Geometric Mean Verified Speedup vs Baseline"
            loading="lazy"
          />
        </figure>
      </div>
    </section>
  )
}
