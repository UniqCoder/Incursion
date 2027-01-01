export type Stage = 'capture' | 'review' | 'challenge' | 'preview' | 'issued'
export const personas = { genuine: 'Genuine worker', padded: 'Padded profile', scripted: 'Scripted fake' }
export type Persona = keyof typeof personas
export type Assessment = 'clear' | 'review' | 'flagged'
export type HeaderMode = 'strict' | 'case_insensitive' | 'remap_sku'
export type AmountRule = 'nonnegative' | 'positive' | 'allow_negative'
export type RowPolicy = 'stop' | 'keep' | 'skip'
export type Verdict = {
  passed: number | null
  total: number
  accepted: boolean
  hint?: string
}
export type AgentStep = {
  tool: string
  label: string
  status: 'ok' | 'warn' | 'blocked'
  summary: string
}
export type Counterfactual = {
  finding: string
  target_status: Assessment
  change_needed: string
}
export type ReviewerDossier = {
  risk_level: 'low' | 'medium' | 'high'
  recommended_action: string
  reviewer_question: string
  event_count: number
  blocking_codes: string[]
  counterfactuals: Counterfactual[]
  limits: string[]
}
export type AgentBrief = {
  summary: string
  reviewer_question: string
  limit_note: string
  provider: string
  model: string
  llm_used: boolean
  guardrail_fallback: boolean
  guardrail_reason?: string
}
export type LlmStatus = {
  provider: string
  model: string
  configured: boolean
}
/** Show `gemma-4-E4B-it-qat` rather than a full registry path and tag. */
export function modelName(model: string) {
  const name = model.split('/').pop() ?? model
  return model.includes('/') ? name.split(':')[0].replace(/-GGUF$/i, '') : name
}
export type RepairPreview = {
  ok: boolean
  rows: [string, string | number][]
  error: string | null
}
export type AgentAnswer = {
  answer: string
  cited_codes: string[]
  provider: string
  model: string
  llm_used: boolean
  guardrail_fallback: boolean
  guardrail_reason?: string
}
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
  challenge: {
    broken_path: string
    available_path: string
    options: string[]
    header_modes?: HeaderMode[]
    amount_rules?: AmountRule[]
    max_attempts: number
    total: number
    combinations?: number
    brief?: string[]
    suite?: string
    preview_sample?: string
  } | null
  agent_steps?: AgentStep[]
  counterfactuals?: Counterfactual[]
  dossier?: ReviewerDossier | null
  brief?: AgentBrief | null
  llm_status?: LlmStatus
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
