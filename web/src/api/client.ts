import type {
  PredictionsParams,
  Competition,
  MissedByDay,
  PaperAccountDetail,
  PaperAccountPage,
  PaperAccountsParams,
  Prediction,
  PredictionPage,
  PredictionSummary,
  PredictRequest,
  SyncReport,
  UpcomingMatch,
} from './types'

/** Thrown for any non-2xx response. `detail` is FastAPI's error detail when present. */
export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

type Query = Record<string, string | number | boolean | null | undefined>

function withQuery(path: string, query?: Query | object): string {
  if (!query) return path
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query) as [string, Query[string]][]) {
    if (value !== undefined && value !== null && value !== '') params.set(key, String(value))
  }
  const qs = params.toString()
  return qs ? `${path}?${qs}` : path
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
  })
  if (!res.ok) {
    let detail: unknown
    try {
      detail = await res.json()
    } catch {
      detail = undefined
    }
    const msg =
      detail && typeof detail === 'object' && 'detail' in detail && typeof detail.detail === 'string'
        ? detail.detail
        : `${res.status} ${res.statusText}`
    throw new ApiError(res.status, msg, detail)
  }
  return (await res.json()) as T
}

export const api = {
  matches: (params: { from: string; to: string; competition?: string }) =>
    request<UpcomingMatch[]>(withQuery('/api/matches', params)),

  syncMatches: () => request<SyncReport[]>('/api/matches/sync', { method: 'POST' }),

  startPrediction: (body: PredictRequest) =>
    request<{ job_id: string }>('/api/predictions', { method: 'POST', body: JSON.stringify(body) }),

  /** URL for the SSE stream of a job; open with EventSource (see usePredictionJob). */
  jobEventsUrl: (jobId: string) => `/api/jobs/${encodeURIComponent(jobId)}/events`,

  predictions: (params: PredictionsParams = {}) =>
    request<PredictionPage>(withQuery('/api/predictions', params)),

  prediction: (id: number | string) => request<Prediction>(`/api/predictions/${encodeURIComponent(String(id))}`),

  teamPredictions: (name: string) =>
    request<PredictionSummary[]>(`/api/teams/${encodeURIComponent(name)}/predictions`),

  competitions: () => request<Competition[]>('/api/competitions'),

  paperAccounts: (params: PaperAccountsParams = {}) =>
    request<PaperAccountPage>(withQuery('/api/paper/accounts', params)),

  paperAccount: (id: number | string) =>
    request<PaperAccountDetail>(`/api/paper/accounts/${encodeURIComponent(String(id))}`),

  paperMissed: (days = 7) => request<MissedByDay>(withQuery('/api/paper/missed', { days })),
}
