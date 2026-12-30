export type Stage = 'capture' | 'review' | 'challenge' | 'preview' | 'issued'
export const personas = { genuine: 'Genuine worker', padded: 'Padded profile', scripted: 'Scripted fake' }
export type Persona = keyof typeof personas
export type Assessment = 'clear' | 'review' | 'flagged'
export type Verdict = { passed: number; total: number; accepted: boolean }
export type Session = {
  id: string
  stage: Stage
  persona?: Persona
  assessment?: {
    status: Assessment
    reason: string
    policy?: string
    coverage?: 'complete' | 'partial' | 'unavailable'
    runner?: { attempted: number; succeeded: number }
    action?: 'plan_test' | 'request_review' | 'hold_claim'
    findings?: { code: string; level: 'info' | 'review' | 'flagged'; message: string }[]
  } | null
  review?: 'continue' | 'insufficient' | null
  attempts: number
  revoked: boolean
  card_id: string | null
  verdict: Verdict | null
  events: { sequence: number; kind: string; detail: string; digest: string }[]
  evidence_intact: boolean
  decision: {
    version: string
    winner: string
    reason: string
    probe?: { template: string; suite: string; checks: string[] }
    claims: { skill: string; importance: number; uncertainty: number; priority: number; template: string | null }[]
  } | null
  challenge: { broken_path: string; available_path: string; options: string[]; max_attempts: number; total: number } | null
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

export async function api<T>(path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch('/api' + path, {
    signal,
    cache: 'no-store',
    ...(body === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    throw new ApiError(response.status, typeof payload.detail === 'string' ? payload.detail : 'The request could not be completed.')
  }
  return response.json()
}
