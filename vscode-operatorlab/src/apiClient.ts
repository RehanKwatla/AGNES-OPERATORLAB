import { isSecureBackendUrl } from './auth'
import { validateBatchResponse } from './candidateParser'
import {
  ApiError,
  type BatchIntelligenceReport,
  type CandidateBatchResponse,
  type CandidateDetail,
  type CandidateGenerationRequest,
  type ExperimentAnalysisResponse,
  type ExperimentCreateRequest,
  type ExperimentDetail,
  type ExperimentItem,
  type HealthResponse,
  type HistoryItem,
  type IntelligentAnalysisRequest,
  type IntelligentAnalysisResponse,
  type OperatorItem,
  type ProjectItem,
  type ReviewResponse,
  type RunResultsResponse,
  type RunStatusResponse,
  type SuggestionResponse,
  type TokenResponse,
} from './types'

export type FetchLike = typeof fetch

export interface ApiClientOptions {
  baseUrl: string
  getToken: () => Promise<string | undefined>
  onUnauthorized?: () => Promise<void> | void
  fetchImpl?: FetchLike
  timeoutMs?: number
}

export class AgnesApiClient {
  private readonly baseUrl: string
  private readonly fetchImpl: FetchLike
  private readonly timeoutMs: number

  constructor(private readonly options: ApiClientOptions) {
    const check = isSecureBackendUrl(options.baseUrl)
    if (!check.ok) {
      throw new ApiError(0, 'insecure_url', check.reason || 'Insecure backend URL.')
    }
    this.baseUrl = check.normalized
    this.fetchImpl = options.fetchImpl ?? fetch
    this.timeoutMs = options.timeoutMs ?? 15_000
  }

  private async request<T>(
    path: string,
    init: { method?: string; body?: unknown; auth?: boolean } = {},
  ): Promise<T> {
    const requireAuth = init.auth !== false
    const headers: Record<string, string> = { Accept: 'application/json' }

    if (requireAuth) {
      const token = await this.options.getToken()
      if (!token) {
        throw new ApiError(401, 'unauthorized', 'Sign in with AGNES: Sign In first.')
      }
      headers.Authorization = `Bearer ${token}`
    }

    let serializedBody: string | undefined
    if (init.body !== undefined) {
      headers['Content-Type'] = 'application/json'
      serializedBody = JSON.stringify(init.body)
    }

    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), this.timeoutMs)
    let response: Response
    try {
      response = await this.fetchImpl(`${this.baseUrl}${path}`, {
        method: init.method ?? 'GET',
        headers,
        body: serializedBody,
        signal: controller.signal,
      })
    } catch (err) {
      if (err instanceof Error && err.name === 'AbortError') {
        throw new ApiError(0, 'timeout', `Request to ${path} timed out after ${this.timeoutMs} ms.`)
      }
      throw new ApiError(0, 'network_error', err instanceof Error ? err.message : 'Network request failed.')
    } finally {
      clearTimeout(timer)
    }

    let payload: unknown = null
    try {
      payload = await response.json()
    } catch {
      if (response.ok) {
        throw new ApiError(response.status, 'invalid_json', 'Backend returned invalid JSON.')
      }
    }

    if (!response.ok) {
      if (response.status === 401 && requireAuth && this.options.onUnauthorized) {
        await this.options.onUnauthorized()
      }
      const errObj =
        payload && typeof payload === 'object' && 'error' in payload
          ? ((payload as { error?: { code?: string; message?: string } }).error ?? {})
          : {}
      const code = typeof errObj.code === 'string' ? errObj.code : `http_${response.status}`
      const message =
        typeof errObj.message === 'string'
          ? errObj.message
          : response.status === 401
            ? 'Session expired or unauthorized. Please sign in again.'
            : response.status === 429
              ? 'Rate limit reached. Please wait before trying again.'
              : `Backend request failed (${response.status}).`
      throw new ApiError(response.status, code, message)
    }

    return payload as T
  }

  async login(email: string, password: string): Promise<TokenResponse> {
    const data = await this.request<TokenResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: { email, password },
      auth: false,
    })
    if (!data || typeof data.access_token !== 'string' || !data.access_token) {
      throw new ApiError(502, 'invalid_json', 'Login response did not include an access token.')
    }
    return data
  }

  async listOperators(): Promise<OperatorItem[]> {
    const data = await this.request<{ items?: OperatorItem[] }>('/api/v1/operators?limit=100', { auth: false })
    return Array.isArray(data?.items) ? data.items : []
  }

  async listProjects(): Promise<ProjectItem[]> {
    const data = await this.request<{ items?: ProjectItem[] }>('/api/v1/projects?limit=100')
    return Array.isArray(data?.items) ? data.items : []
  }

  async listExperiments(projectId?: string): Promise<ExperimentItem[]> {
    const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}&limit=100` : '?limit=100'
    const data = await this.request<{ items?: ExperimentItem[] }>(`/api/v1/experiments${qs}`)
    return Array.isArray(data?.items) ? data.items : []
  }

  async generateCandidates(
    experimentId: string,
    payload: CandidateGenerationRequest,
  ): Promise<CandidateBatchResponse> {
    const raw = await this.request<unknown>(
      `/api/v1/experiments/${encodeURIComponent(experimentId)}/candidates/generate`,
      { method: 'POST', body: payload },
    )
    return validateBatchResponse(raw)
  }

  async getCandidateBatch(batchId: string): Promise<CandidateBatchResponse> {
    const raw = await this.request<unknown>(`/api/v1/candidates/batches/${encodeURIComponent(batchId)}`)
    return validateBatchResponse(raw)
  }

  async getBatchIntelligence(batchId: string): Promise<BatchIntelligenceReport> {
    return await this.request<BatchIntelligenceReport>(
      `/api/v1/candidates/batches/${encodeURIComponent(batchId)}/intelligence`,
    )
  }

  async getCandidateDetail(candidateId: string): Promise<CandidateDetail> {
    const raw = await this.request<CandidateDetail>(`/api/v1/candidates/${encodeURIComponent(candidateId)}`)
    if (!raw || typeof raw.candidate_id !== 'string' || typeof raw.source_code !== 'string') {
      throw new ApiError(502, 'invalid_json', 'Candidate detail response is missing required fields.')
    }
    return raw
  }

  async triggerRun(experimentId: string): Promise<{ id: string; status: string }> {
    return await this.request<{ id: string; status: string }>('/api/v1/runs', {
      method: 'POST',
      body: { experiment_id: experimentId },
    })
  }

  async analyzeCode(payload: IntelligentAnalysisRequest): Promise<IntelligentAnalysisResponse> {
    return await this.request<IntelligentAnalysisResponse>('/api/v1/analysis/code', {
      method: 'POST',
      body: payload,
    })
  }

  async createExperiment(payload: ExperimentCreateRequest): Promise<ExperimentItem> {
    return await this.request<ExperimentItem>('/api/v1/experiments', {
      method: 'POST',
      body: payload,
    })
  }

  async health(): Promise<HealthResponse> {
    return await this.request<HealthResponse>('/api/v1/health', { auth: false })
  }

  async createProject(name: string, description = ''): Promise<ProjectItem> {
    return await this.request<ProjectItem>('/api/v1/projects', {
      method: 'POST',
      body: { name, description },
    })
  }

  async getExperiment(experimentId: string): Promise<ExperimentDetail> {
    return await this.request<ExperimentDetail>(`/api/v1/experiments/${encodeURIComponent(experimentId)}`)
  }

  async updateExperiment(
    experimentId: string,
    payload: {
      name?: string
      rows?: number
      cols?: number
      inner_dim?: number
      density?: number
      seed?: number
      atol?: number
    },
  ): Promise<ExperimentDetail> {
    return await this.request<ExperimentDetail>(`/api/v1/experiments/${encodeURIComponent(experimentId)}`, {
      method: 'PATCH',
      body: payload,
    })
  }

  async updateBaselineSource(
    experimentId: string,
    filename: string,
    content: string,
  ): Promise<ExperimentDetail> {
    return await this.request<ExperimentDetail>(`/api/v1/experiments/${encodeURIComponent(experimentId)}/source`, {
      method: 'PUT',
      body: { filename, content, origin: 'editor' },
    })
  }

  async saveCandidate(experimentId: string, filename: string, content: string): Promise<ExperimentDetail> {
    return await this.request<ExperimentDetail>(`/api/v1/experiments/${encodeURIComponent(experimentId)}/candidate`, {
      method: 'POST',
      body: { filename, content, origin: 'editor' },
    })
  }

  async analyzeExperiment(experimentId: string): Promise<ExperimentAnalysisResponse> {
    return await this.request<ExperimentAnalysisResponse>(
      `/api/v1/experiments/${encodeURIComponent(experimentId)}/analysis`,
      { method: 'POST' },
    )
  }

  async getStoredAnalysis(experimentId: string): Promise<ExperimentAnalysisResponse> {
    return await this.request<ExperimentAnalysisResponse>(
      `/api/v1/experiments/${encodeURIComponent(experimentId)}/analysis`,
    )
  }

  async suggestCandidate(experimentId: string): Promise<SuggestionResponse> {
    return await this.request<SuggestionResponse>(
      `/api/v1/experiments/${encodeURIComponent(experimentId)}/suggestions`,
      { method: 'POST' },
    )
  }

  async reviewSource(sourceId: string, decision: 'approved' | 'rejected', note = ''): Promise<ReviewResponse> {
    return await this.request<ReviewResponse>(`/api/v1/sources/${encodeURIComponent(sourceId)}/review`, {
      method: 'POST',
      body: { decision, note },
    })
  }

  async getRunStatus(runId: string): Promise<RunStatusResponse> {
    return await this.request<RunStatusResponse>(`/api/v1/runs/${encodeURIComponent(runId)}/status`)
  }

  async getRunResults(runId: string): Promise<RunResultsResponse> {
    return await this.request<RunResultsResponse>(`/api/v1/runs/${encodeURIComponent(runId)}/results`)
  }

  async cancelRun(runId: string): Promise<RunStatusResponse> {
    return await this.request<RunStatusResponse>(`/api/v1/runs/${encodeURIComponent(runId)}/cancel`, {
      method: 'POST',
    })
  }

  async listHistory(query?: string, status?: string): Promise<HistoryItem[]> {
    const params = new URLSearchParams({ limit: '50' })
    if (query) params.set('q', query)
    if (status) params.set('status', status)
    const data = await this.request<{ items?: HistoryItem[] }>(`/api/v1/history?${params.toString()}`)
    return Array.isArray(data?.items) ? data.items : []
  }
}
