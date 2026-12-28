import { expect, test } from '@playwright/test'

/**
 * G15-B Browser E2E Suite for AGNES OperatorLab.
 *
 * NOTE: Live backend services (FastAPI + PostgreSQL) are not started by this
 * local preview config. Tests explicitly separate:
 *   1. Real browser UI/offline/demo flows (no API mocks except blocking /api to simulate offline cleanly)
 *   2. Mocked API-boundary contract checks (explicitly tagged `[mocked-api]`)
 */

const MOCK_OPERATORS = [
  { id: 'op-blocked-gemm', code: 'blocked-gemm', name: 'Blocked GEMM', category: 'Matrix', summary: 'Cache-aware dense matrix multiplication', tag: 'MATRIX · O(n³)', symbol: '▦', complexity: 'O(n^3)', executable: true, generation_enabled: true, generation_disabled_reason: null },
  { id: 'op-sparse-gemm', code: 'sparse-gemm', name: 'Sparse GEMM', category: 'Matrix', summary: 'Sparse matrix multiplication in CSR format', tag: 'SPARSE · CSR', symbol: '▤', complexity: 'SpGEMM', executable: true, generation_enabled: true, generation_disabled_reason: null },
  { id: 'op-batched-gemm', code: 'batched-gemm', name: 'Batched GEMM', category: 'Matrix', summary: 'Grouped matrix products across batches', tag: 'BATCH · GPU', symbol: '▧', complexity: 'O(n^3)', executable: false, generation_enabled: false, generation_disabled_reason: 'Catalog only.' },
  { id: 'op-layer-normalization', code: 'layer-normalization', name: 'Layer normalization', category: 'Neural', summary: 'Stable normalization across feature axes', tag: 'NEURAL · VECTOR', symbol: '⊙', complexity: 'O(n)', executable: true, generation_enabled: true, generation_disabled_reason: null },
  { id: 'op-radix-4-fft', code: 'radix-4-fft', name: 'Radix-4 FFT', category: 'Signal', summary: 'Fast Fourier transform (arbitrary N vs numpy.fft.fft)', tag: 'SIGNAL · O(n log n)', symbol: '⌁', complexity: 'O(n log n)', executable: true, generation_enabled: false, generation_disabled_reason: 'AI generation intentionally disabled for radix-4-fft.' },
  { id: 'op-fir-convolution', code: 'fir-convolution', name: 'FIR convolution', category: 'Signal', summary: 'Windowed finite impulse response filter', tag: 'SIGNAL · FIR', symbol: '∿', complexity: 'O(n)', executable: true, generation_enabled: true, generation_disabled_reason: null },
  { id: 'op-dot-product', code: 'dot-product', name: 'Dot product', category: 'Vector', summary: 'Fused multiply and accumulate reduction', tag: 'VECTOR · FMA', symbol: '·', complexity: 'O(n)', executable: true, generation_enabled: true, generation_disabled_reason: null },
]

async function enterMockedWorkspace(page: import('@playwright/test').Page) {
  await page.route('**/api/v1/health', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ status: 'ok', agnes_configured: false }) }),
  )
  await page.route('**/api/v1/operators**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: MOCK_OPERATORS }) }),
  )
  await page.route('**/api/v1/auth/me', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ id: 'u1', display_name: 'QA User', email: 'qa@example.com', workspace_id: 'w1' }) }),
  )
  await page.route('**/api/v1/projects**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [{ id: 'p1', name: 'Demo Project', description: 'QA', status: 'active', experiment_count: 0, last_run_at: null }] }) }),
  )
  await page.route('**/api/v1/history**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [] }) }),
  )
  await page.route('**/api/v1/activity**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [] }) }),
  )
  await page.route('**/api/v1/settings**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ email: 'qa@example.com', display_name: 'QA User', role: 'QA', timezone: 'UTC', default_language: 'Python', default_objective: 'speed', default_atol: 1e-6, require_verification: true, reduced_motion: true }) }),
  )
  await page.route('**/api/v1/usage**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ window: '7d', total_runs: 0, succeeded_runs: 0, failed_runs: 0, verified_passes: 0, cpu_seconds: 0, throughput: [] }) }),
  )
  await page.route('**/api/v1/experiments', route => {
    if (route.request().method() === 'POST') {
      const body = route.request().postDataJSON() as Record<string, unknown>
      const op = MOCK_OPERATORS.find(item => item.id === body.operator_id)
      return route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify({
          id: 'exp-created', project_id: String(body.project_id ?? 'p1'),
          operator_id: String(body.operator_id), operator_name: op?.name ?? 'Unknown',
          name: String(body.name ?? 'E2E Exp'), status: 'draft', rows: 8, cols: 8, inner_dim: 8,
          density: 0.25, seed: 11, atol: 1e-6,
          sources: [{ id: 's1', role: 'baseline', filename: 'baseline.py', content: 'import numpy as np\n\ndef radix4_fft(values, _unused=None):\n    return np.fft.fft(values)\n', origin: 'builtin', model_name: null, model_metadata: null }],
        }),
      })
    }
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [] }) })
  })
  await page.route('**/api/v1/experiments/exp-created**', route =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        id: 'exp-created', project_id: 'p1', operator_id: 'op-radix-4-fft', operator_name: 'Radix-4 FFT',
        name: 'Radix-4 FFT E2E', status: 'draft', rows: 8, cols: 8, inner_dim: 8, density: 0.25, seed: 11, atol: 1e-6,
        sources: [{ id: 's1', role: 'baseline', filename: 'baseline.py', content: 'import numpy as np\n\ndef radix4_fft(values, _unused=None):\n    return np.fft.fft(values)\n', origin: 'builtin', model_name: null, model_metadata: null }],
        items: [],
      }),
    }),
  )
  await page.addInitScript(() => {
    sessionStorage.setItem('operatorlab-token', 'mock-jwt-token')
  })
  await page.goto('/')
  await page.getByRole('button', { name: /launch workspace/i }).first().click()
  await expect(page.getByText(/Optimization workspace/i).first()).toBeVisible()
}

test.describe('G15-B: Landing, navigation, Pricing & Onboarding', () => {
  test('renders landing page, operator catalog counts, and accurate grid note', async ({ page }) => {
    await page.route('**/api/v1/**', route => route.abort())
    await page.goto('/')

    await expect(page.getByText(/AGNES/i).first()).toBeVisible()
    const operatorsSection = page.locator('#operators')
    await operatorsSection.scrollIntoViewIfNeeded()

    await expect(operatorsSection.getByText('15', { exact: true })).toBeVisible()
    await expect(operatorsSection.getByText('9', { exact: true })).toBeVisible()
    await expect(operatorsSection.getByText('8', { exact: true })).toBeVisible()
    await expect(
      operatorsSection.getByText(/9 executable, 8 AI generation-enabled/i),
    ).toBeVisible()
    await expect(
      operatorsSection.getByText(/Sparse GEMM runs\. The other entries stay visible/i),
    ).toHaveCount(0)
  })

  test('opens Pricing view from landing navigation', async ({ page }) => {
    await page.route('**/api/v1/**', route => route.abort())
    await page.goto('/')

    const pricingNav = page.getByRole('button', { name: /pricing/i }).or(page.getByRole('link', { name: /pricing/i })).first()
    await expect(pricingNav).toBeVisible()
    await pricingNav.click()
    await expect(page.getByText(/₹|INR|Free|Starter|Pro/i).first()).toBeVisible()
  })
})

test.describe('G15-B: Demo workspace, catalog, G-08 isolation & Nucleus gating', () => {
  test('surfaces offline API error on demo sign-in without fake login (DEF-G15-001)', async ({ page }) => {
    const pageErrors: string[] = []
    page.on('pageerror', err => pageErrors.push(err.message))
    await page.route('**/api/v1/**', route =>
      route.fulfill({
        status: 503,
        contentType: 'application/json',
        body: JSON.stringify({ error: { code: 'service_unavailable', message: 'Backend offline in local E2E.' } }),
      }),
    )
    await page.goto('/')
    await page.getByRole('button', { name: /launch workspace/i }).first().click()
    await expect(page.getByText(/requires a reachable API; offline demo sessions are not supported/i)).toBeVisible()
    await page.getByRole('button', { name: /use demo account/i }).click()
    await expect(page.getByRole('alert')).toContainText(/Backend offline in local E2E/i)
    expect(pageErrors).toEqual([])
  })

  test('renders workspace cleanly with no page errors [mocked-api]', async ({ page }) => {
    const pageErrors: string[] = []
    page.on('pageerror', err => pageErrors.push(err.message))

    await enterMockedWorkspace(page)
    await expect(page.getByText(/API READY/i).first()).toBeVisible()
    expect(pageErrors).toEqual([])
  })

  test('enforces 3-tier operator catalog distinctions and radix-4-fft generation gating [mocked-api]', async ({ page }) => {
    await enterMockedWorkspace(page)

    await page.getByRole('button', { name: /Operator Workspace/i }).first().click()
    const select = page.locator('#ws-operator')
    await expect(select).toBeVisible()

    const optionsText = await select.locator('option').allTextContents()
    expect(optionsText.some(t => t.includes('Sparse GEMM') && !t.includes('catalog only') && !t.includes('gen disabled'))).toBe(true)
    expect(optionsText.some(t => t.includes('FIR convolution') && !t.includes('catalog only'))).toBe(true)
    expect(optionsText.some(t => t.includes('Radix-4 FFT') && t.includes('executable · gen disabled'))).toBe(true)
    expect(optionsText.some(t => t.includes('Batched GEMM') && t.includes('catalog only'))).toBe(true)

    // Switch to Radix-4 FFT and save an experiment
    await select.selectOption({ value: 'op-radix-4-fft' })
    await page.locator('#ws-name').fill('Radix-4 FFT E2E')
    await Promise.all([
      page.waitForResponse(res => res.url().includes('/api/v1/experiments') && res.request().method() === 'POST'),
      page.getByRole('button', { name: /Save experiment/i }).click(),
    ])
    await expect(page.getByText(/Active: Radix-4 FFT E2E/i)).toBeVisible()

    // Optimization Workspace: NucleusBatchPanel must be mounted & visible (DEF-G15-002),
    // baseline must be radix4_fft (never sparse_gemm), and generation disabled
    await page.getByRole('button', { name: /Optimization Workspace/i }).first().click()
    await expect(page.getByText(/Nucleus Sampling/i).first()).toBeVisible()
    await expect(page.getByText(/Operator not enabled for Nucleus Sampling/i)).toBeVisible()
    await expect(page.getByRole('button', { name: /Generate 5 candidates/i })).toBeDisabled()
    await expect(page.getByText(/def radix4_fft/i)).toBeVisible()
    await expect(page.getByText(/def sparse_gemm/i)).toHaveCount(0)

    // AI Analysis: Generate suggestion must also be disabled for radix-4-fft
    await page.getByRole('button', { name: /AI Analysis/i }).first().click()
    await expect(page.getByRole('button', { name: /Generate suggestion/i })).toBeDisabled()
  })

  test('keeps Candidate and Baseline editor buffers independent (G-08) [mocked-api]', async ({ page }) => {
    await enterMockedWorkspace(page)
    await page.getByRole('button', { name: /Operator Workspace/i }).first().click()

    const candEditor = page.getByLabel('Candidate source editor')
    await expect(candEditor).toBeEditable()
    await candEditor.fill('# CANDIDATE_ONLY_MARKER\ndef sparse_gemm(A, B):\n    return A @ B\n')

    await page.getByRole('button', { name: /^Baseline$/ }).click()
    const baseEditor = page.getByLabel('Baseline source editor')
    await expect(baseEditor).toBeEditable()
    await baseEditor.fill('# BASELINE_ONLY_MARKER\ndef sparse_gemm(A, B):\n    return A @ B\n')

    await page.getByRole('button', { name: /^Candidate$/ }).click()
    await expect(candEditor).toHaveValue(/CANDIDATE_ONLY_MARKER/)
    await expect(candEditor).not.toHaveValue(/BASELINE_ONLY_MARKER/)

    await page.locator('#ws-operator').selectOption({ value: 'op-dot-product' })
    await expect(candEditor).toHaveValue(/CANDIDATE_ONLY_MARKER/)
  })
})

test.describe('G15-B: Measurement trust presentation [mocked-api]', () => {
  test('renders UNVERIFIED / MEASUREMENT_FAILED / MEASUREMENT_VERIFIED correctly [mocked-api]', async ({ page }) => {
    const scenarios = [
      {
        label: 'missing status fails closed to UNVERIFIED',
        measurement_status: undefined,
        measurement_trust_state: undefined,
        measurement_verified: undefined,
        verification_status: 'pass',
        speedup: 2.5,
        expectBadge: /SPEEDUP · UNVERIFIED/i,
        expectSpeedupShown: false,
      },
      {
        label: 'conflicting canonical and legacy status fails closed',
        measurement_status: 'MEASUREMENT_VERIFIED',
        measurement_trust_state: 'UNVERIFIED',
        measurement_verified: true,
        verification_status: 'pass',
        speedup: 2.5,
        expectBadge: /SPEEDUP · MEASUREMENT_FAILED/i,
        expectSpeedupShown: false,
      },
      {
        label: 'failed verification never displays verified speedup',
        measurement_status: 'MEASUREMENT_VERIFIED',
        measurement_trust_state: undefined,
        measurement_verified: true,
        verification_status: 'fail',
        speedup: 2.5,
        expectBadge: /SPEEDUP · MEASUREMENT_FAILED/i,
        expectSpeedupShown: false,
      },
      {
        label: 'verified measurement displays trusted speedup',
        measurement_status: 'MEASUREMENT_VERIFIED',
        measurement_trust_state: undefined,
        measurement_verified: true,
        verification_status: 'pass',
        speedup: 1.75,
        expectBadge: /SPEEDUP · MEASUREMENT_VERIFIED/i,
        expectSpeedupShown: true,
      },
    ]

    for (const s of scenarios) {
      await page.unrouteAll({ behavior: 'ignoreErrors' })
      await page.route('**/api/v1/health', route =>
        route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ status: 'ok', agnes_configured: false }) }),
      )
      await page.route('**/api/v1/operators**', route =>
        route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            items: [{
              id: 'op-1', code: 'sparse-gemm', name: 'Sparse GEMM', category: 'Matrix',
              summary: 'CSR multiply', tag: 'SPARSE · CSR', symbol: '▤', complexity: 'SpGEMM',
              executable: true, generation_enabled: true, generation_disabled_reason: null,
            }],
          }),
        }),
      )
      await page.route('**/api/v1/auth/me', route =>
        route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ id: 'u1', display_name: 'QA User', email: 'qa@example.com', workspace_id: 'w1' }) }),
      )
      await page.route('**/api/v1/projects**', route =>
        route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [] }) }),
      )
      await page.route('**/api/v1/history**', route =>
        route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            items: [{
              experiment_id: 'exp-1', name: 'Test Exp', project_name: 'Proj', operator_name: 'Sparse GEMM',
              status: 'succeeded', run_id: 'run-1', run_status: 'succeeded',
              verification_status: s.verification_status, speedup: s.speedup, updated_at: '2026-12-29T00:00:00Z',
            }],
          }),
        }),
      )
      await page.route('**/api/v1/activity**', route =>
        route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [] }) }),
      )
      await page.route('**/api/v1/settings**', route =>
        route.fulfill({
          status: 200, contentType: 'application/json',
          body: JSON.stringify({
            email: 'qa@example.com', display_name: 'QA User', role: 'QA', timezone: 'UTC',
            default_language: 'Python', default_objective: 'speed', default_atol: 1e-6,
            require_verification: true, reduced_motion: true,
          }),
        }),
      )
      await page.route('**/api/v1/usage**', route =>
        route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ window: '7d', total_runs: 1, succeeded_runs: 1, failed_runs: 0, verified_passes: 1, cpu_seconds: 0.1, throughput: [] }) }),
      )
      await page.route('**/api/v1/experiments/exp-1', route =>
        route.fulfill({
          status: 200, contentType: 'application/json',
          body: JSON.stringify({
            id: 'exp-1', project_id: 'p1', operator_id: 'op-1', operator_name: 'Sparse GEMM',
            name: 'Test Exp', status: 'succeeded', rows: 8, cols: 8, inner_dim: 8, density: 0.25, seed: 1, atol: 1e-6,
            sources: [],
          }),
        }),
      )
      await page.route('**/api/v1/experiments/exp-1/runs**', route =>
        route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [] }) }),
      )
      await page.route('**/api/v1/runs/run-1/results', route =>
        route.fulfill({
          status: 200, contentType: 'application/json',
          body: JSON.stringify({
            run: { id: 'run-1', status: 'succeeded', error_message: null, execution_environment: {} },
            verification: {
              status: s.verification_status, max_abs_error: 0, max_rel_error: 0, mean_abs_error: 0,
              execution_status: 'succeeded', atol: 1e-6, cases: [],
            },
            benchmark: {
              baseline_median_seconds: 0.02,
              candidate_median_seconds: 0.01,
              baseline_sample_seconds: [0.02],
              candidate_sample_seconds: [0.01],
              speedup: s.speedup,
              runtime_improvement_percent: 42.0,
              memory_reduction_percent: 0,
              baseline_peak_rss_bytes: 1024,
              candidate_peak_rss_bytes: 1024,
              baseline_peak_tracemalloc_bytes: 512,
              candidate_peak_tracemalloc_bytes: 512,
              measurement_status: s.measurement_status,
              measurement_trust_state: s.measurement_trust_state,
              measurement_verified: s.measurement_verified,
              measurement_method: 'host_wall_process',
            },
          }),
        }),
      )

      await page.addInitScript(() => {
        sessionStorage.setItem('operatorlab-token', 'mock-jwt-token')
        sessionStorage.setItem('operatorlab-experiment', 'exp-1')
      })
      await page.goto('/')
      await page.getByRole('button', { name: /launch workspace/i }).first().click()
      await page.getByRole('button', { name: /Benchmark Lab/i }).first().click()

      await expect(page.getByText(s.expectBadge), s.label).toBeVisible()
      if (s.expectSpeedupShown) {
        await expect(page.getByText(`${s.speedup.toFixed(3)}×`), s.label).toBeVisible()
      } else {
        await expect(page.getByText(`${s.speedup.toFixed(3)}×`), s.label).toHaveCount(0)
      }
    }
  })
})

test.describe('G15-B: Responsive desktop & mobile layouts', () => {
  const viewports = [
    { name: 'desktop-1440', width: 1440, height: 900 },
    { name: 'laptop-1280', width: 1280, height: 800 },
    { name: 'tablet-862', width: 862, height: 900 },
    { name: 'tablet-768', width: 768, height: 900 },
    { name: 'mobile-390', width: 390, height: 844 },
    { name: 'small-mobile-360', width: 360, height: 800 },
  ]

  for (const vp of viewports) {
    test(`no horizontal overflow and Radix-4 FFT tag fits card at ${vp.name}`, async ({ page }) => {
      await page.route('**/api/v1/**', route => route.abort())
      await page.setViewportSize({ width: vp.width, height: vp.height })
      await page.goto('/')
      await page.locator('#operators').scrollIntoViewIfNeeded()

      const hasOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth + 1,
      )
      expect(hasOverflow, `Horizontal overflow at ${vp.width}px`).toBe(false)

      const fftCard = page.locator('.lp-op-card', { hasText: 'Radix-4 FFT' })
      const fftTag = fftCard.locator('code')
      await expect(fftCard).toBeVisible()
      const cardBox = await fftCard.boundingBox()
      const tagBox = await fftTag.boundingBox()
      expect(cardBox).not.toBeNull()
      expect(tagBox).not.toBeNull()
      if (!cardBox || !tagBox) return
      expect(tagBox.x + tagBox.width).toBeLessThanOrEqual(cardBox.x + cardBox.width + 1)
    })
  }
})
