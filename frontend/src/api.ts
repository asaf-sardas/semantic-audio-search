// Typed client for the backend API. Types mirror the backend's Pydantic schemas.

export type ContentStatus =
  | 'pending'
  | 'extracting_media'
  | 'transcribing'
  | 'generating_vectors'
  | 'ready'
  | 'failed'

export interface Content {
  id: string
  url: string
  title: string
  thumbnail_url: string | null
  duration: number | null
  source_type: 'youtube' | 'podcast' | 'other'
  status: ContentStatus
  created_at: string
  last_searched_at: string | null
}

export interface SearchResult {
  start_time: number
  end_time: number
  text: string
  relevance_score: number
}

export interface SearchResponse {
  id: string | null
  query: string
  results: SearchResult[]
}

export interface User {
  id: string
  email: string
  role: string
  created_at: string
}

export interface HistoryItem {
  id: string
  user_id: string
  content_id: string
  search_query: string
  results: SearchResult[]
  searched_at: string
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** FastAPI errors: {"detail": "text"}, or for validation errors {"detail": [{msg, loc}, ...]}. */
export function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((d: { msg?: string; loc?: unknown[] }) => {
        const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : undefined
        return field ? `${String(field)}: ${d.msg ?? 'invalid'}` : (d.msg ?? 'invalid')
      })
      .join('; ')
  }
  return `Request failed (${status})`
}

const BASE = '/api/v1'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(BASE + path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, errorMessage(body, response.status))
  return body as T
}

const json = (data: unknown) => JSON.stringify(data)
const enc = encodeURIComponent

export const api = {
  processContent: (url: string) =>
    request<Content>('/content/process', { method: 'POST', body: json({ url, source_type: 'youtube' }) }),

  getContent: (id: string) => request<Content>(`/content/${enc(id)}`),

  statusEventsUrl: (id: string) => `${BASE}/content/${enc(id)}/events`,

  search: (contentId: string, query: string, topK: number, userId?: string) =>
    request<SearchResponse>(`/search/${userId ? `?user_id=${enc(userId)}` : ''}`, {
      method: 'POST',
      body: json({ query, content_id: contentId, top_k: topK }),
    }),

  register: (email: string, password: string) =>
    request<User>('/auth/register', { method: 'POST', body: json({ email, password }) }),

  login: (email: string, password: string) =>
    request<User>('/auth/login', { method: 'POST', body: json({ email, password }) }),

  getHistory: (userId: string) => request<HistoryItem[]>(`/users/history?user_id=${enc(userId)}`),

  deleteHistoryItem: (userId: string, historyId: string) =>
    request<{ message: string }>(`/users/history/${enc(historyId)}?user_id=${enc(userId)}`, { method: 'DELETE' }),

  clearHistory: (userId: string) =>
    request<{ message: string; deleted: number }>(`/users/history?user_id=${enc(userId)}`, { method: 'DELETE' }),
}

/** 75 -> "1:15", 3725 -> "1:02:05" */
export function formatTime(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = String(s % 60).padStart(2, '0')
  return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`
}
