import type {
  GenerateResponse,
  GetPlanResponse,
  Guest,
  HistorySnapshot,
  MoveResult,
  PlanMutationResponse,
  ReoptimizeResponse,
  UploadResponse,
  VenuePayload,
} from '../types'

const DEFAULT_PLAN_ID = 'demo-plan'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })
  let payload: unknown
  try {
    payload = await response.json()
  } catch {
    throw new Error(`The API returned a non-JSON response (${response.status}).`)
  }
  if (response.status >= 500) {
    const message =
      payload && typeof payload === 'object' && 'error' in payload
        ? String((payload as { error: unknown }).error)
        : 'The local API failed.'
    throw new Error(message)
  }
  return payload as T
}

function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: 'POST', body: JSON.stringify(body) })
}

export const api = {
  planId: DEFAULT_PLAN_ID,

  getVenue: () => request<VenuePayload>('/api/venue'),

  getSampleCsv: async () => {
    const payload = await request<{ filename: string; content: string }>(
      '/api/sample-csv',
    )
    return payload
  },

  uploadCsv: (filename: string, content: string, planId = DEFAULT_PLAN_ID) =>
    post<UploadResponse>('/api/upload', { planId, filename, content }),

  generatePlan: (
    planId = DEFAULT_PLAN_ID,
    venueId = 'winter_banquet_hall_v1',
    localSearchTimeBudgetSeconds = 1,
  ) =>
    post<GenerateResponse>('/api/plans/generate', {
      planId,
      venueId,
      localSearchTimeBudgetSeconds,
    }),

  getPlan: (planId = DEFAULT_PLAN_ID) =>
    request<GetPlanResponse>(`/api/plans/${encodeURIComponent(planId)}`),

  validateMove: (
    input: {
      guestIds: string[]
      toTableId: string
      fromTableId?: string | null
      swapWithGuestIds?: string[]
    },
    planId = DEFAULT_PLAN_ID,
  ) =>
    post<MoveResult>(`/api/plans/${encodeURIComponent(planId)}/validate-move`, input),

  commitMove: (
    input: {
      guestIds: string[]
      toTableId: string
      fromTableId?: string | null
      swapWithGuestIds?: string[]
    },
    planId = DEFAULT_PLAN_ID,
  ) =>
    post<PlanMutationResponse>(
      `/api/plans/${encodeURIComponent(planId)}/commit-move`,
      input,
    ),

  restorePlan: (snapshot: HistorySnapshot, planId = DEFAULT_PLAN_ID) =>
    post<PlanMutationResponse>(`/api/plans/${encodeURIComponent(planId)}/restore`, {
      snapshot,
    }),

  reoptimize: (
    guests: Guest[],
    venueId = 'winter_banquet_hall_v1',
    planId = DEFAULT_PLAN_ID,
  ) =>
    post<ReoptimizeResponse>(
      `/api/plans/${encodeURIComponent(planId)}/reoptimize`,
      { guests, venueId, localSearchTimeBudgetSeconds: 0.5 },
    ),
}
