import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import type { BatchIntelligenceReport } from '../types'
import { renderDashboardHtml } from '../webview'

describe('Phase 3.5 Optimization Intelligence Webview UI', () => {
  it('renders diversity, AST strategy, LLM mismatch, stability metrics, and unavailable dashes', () => {
    const intelligence: BatchIntelligenceReport = {
      batch_id: 'batch-p35',
      status: 'partial',
      winner_summary: 'Winner: cand-111 (Direct Compiled CSR Dispatch), verified pass, speedup=2.500x, stability=stable.',
      measured_evidence_only: true,
      diversity: {
        total_candidates: 2,
        valid_unique_candidates: 2,
        exact_duplicates: 0,
        near_duplicate_pairs: [],
        strategy_coverage: { csr_direct_dispatch: 1, hybrid_or_custom: 1 },
        distinct_strategies: 2,
        mean_pairwise_similarity: 0.42,
        diversity_score: 0.748,
        diagnostics: ['Healthy structural diversity.'],
      },
      candidates: [
        {
          candidate_id: 'cand-11111111',
          strategy: {
            category: 'csr_direct_dispatch',
            name: 'Direct Compiled CSR Dispatch',
            description: 'Uses A @ B.',
            trade_offs: 'Limited custom fusion.',
            evidence_source: 'ast_verified',
            ast_signals: ['matmul_operator'],
            claimed_note: 'Custom tiled kernel',
            claim_matches_ast: false,
          },
          diff_added_lines: 2,
          diff_removed_lines: 1,
          verification_status: 'pass',
          execution_status: 'succeeded',
          outcome_explanation: 'Passed numerical verification.',
          speedup: 2.5,
          rank: 1,
          stability: {
            sample_count: 3,
            median_seconds: 0.004,
            min_seconds: 0.0038,
            max_seconds: 0.0042,
            iqr_seconds: 0.0002,
            cv: 0.032,
            rating: 'stable',
          },
        },
        {
          candidate_id: 'cand-22222222',
          strategy: {
            category: 'hybrid_or_custom',
            name: 'Hybrid / Custom Strategy',
            description: 'Custom.',
            trade_offs: 'Unverified.',
            evidence_source: 'ast_verified',
            ast_signals: [],
            claimed_note: null,
            claim_matches_ast: null,
          },
          diff_added_lines: 0,
          diff_removed_lines: 0,
          verification_status: 'fail',
          execution_status: 'succeeded',
          outcome_explanation: 'Failed <script>alert(1)</script> verification.',
          speedup: null,
          rank: null,
          stability: null,
        },
      ],
    }

    const html = renderDashboardHtml({
      apiUrl: 'http://127.0.0.1:8000',
      intelligence,
    })
    assert.ok(html.includes('Optimization Intelligence'))
    assert.ok(html.includes('Direct Compiled CSR Dispatch'))
    assert.ok(html.includes('ast_verified'))
    assert.ok(html.includes('Mismatch'))
    assert.ok(html.includes('0.7480'))
    assert.ok(html.includes('0.4200'))
    assert.ok(html.includes('4.000 ms'))
    assert.ok(html.includes('0.0320'))
    assert.ok(html.includes('stable'))
    assert.ok(!html.includes('<script>alert(1)</script>'))
    assert.ok(html.includes('&lt;script&gt;alert(1)&lt;/script&gt;'))
  })
})
