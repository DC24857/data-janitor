import type {
  CleanOptions,
  CleanResult,
  Entitlement,
  Job,
} from './types'

const API = '/api'

class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    credentials: 'include',
    ...init,
  })

  if (!response.ok) {
    let detail = `Error ${response.status}`
    try {
      const body = await response.json()
      detail = body.detail ?? detail
    } catch {
      // the response had no JSON body, keep the generic message
    }
    throw new ApiError(detail, response.status)
  }

  return (await response.json()) as T
}

export async function analyzeFile(file: File): Promise<Job> {
  const body = new FormData()
  body.append('file', file)
  return request<Job>('/analyze', { method: 'POST', body })
}

export async function cleanJob(
  jobId: string,
  options: CleanOptions,
): Promise<CleanResult> {
  return request<CleanResult>(`/jobs/${jobId}/clean`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ options }),
  })
}

export function getEntitlement(): Promise<Entitlement> {
  return request<Entitlement>('/billing/status')
}

export function createCheckout(
  email: string,
  plan: 'lifetime' | 'monthly',
): Promise<{ url: string; session_id: string; provider: string }> {
  return request('/billing/checkout', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, plan }),
  })
}

export function confirmCheckout(
  sessionId: string,
): Promise<{ message: string; plan: string | null }> {
  return request(`/billing/confirm?session_id=${encodeURIComponent(sessionId)}`, {
    method: 'POST',
  })
}

export function claimPurchase(
  email: string,
): Promise<{ message: string; plan: string | null }> {
  return request('/billing/claim', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  })
}

export function downloadUrl(jobId: string, format: string): string {
  return `${API}/jobs/${jobId}/download?fmt=${encodeURIComponent(format)}`
}

export { ApiError }
