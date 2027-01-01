import { z } from 'zod'
import { api } from './api'

const base64url = z.string().regex(/^[A-Za-z0-9_-]+$/)
const envelope = z.object({ kid: z.string(), payload: base64url, signature: base64url })
const key = z.object({ kid: z.string(), public_key: base64url })
const digest = z.string().regex(/^[a-f0-9]{64}$/)
const time = z.string().datetime({ offset: true })
const witnessSchema = z.object({
  schema: z.literal('saakshi.witness.v1'), head: digest, observed_at: time, runtime_digest: digest.optional(),
})
const judgeSchema = z.object({
  schema: z.literal('saakshi.judge.v1'), head: digest, suite: z.enum(['csv-repair.v2', 'csv-repair.v3', 'csv-repair.v4']),
  variant: z.string().regex(/^[a-f0-9]{16}$/), skill: z.literal('csv-repair'),
  passed: z.number().int().positive(), total: z.number().int().positive(),
}).refine((data) => data.passed === data.total && data.total === (data.suite === 'csv-repair.v2' ? 4 : 6), {
  message: 'Judge receipt test count does not match the suite.',
})
const runnerSchema = z.object({
  schema: z.literal('saakshi.runner.v1'), scope: z.literal('local-brokered-csv.v1'),
  head: digest, runtime_digest: digest, nonce: z.string().regex(/^[a-f0-9]{32}$/),
  coverage: z.enum(['complete', 'partial']),
  attempted: z.number().int().nonnegative(), succeeded: z.number().int().nonnegative(),
  observed_at: time,
})
const cardSchema = z.object({
  schema: z.enum(['saakshi.card.v1', 'saakshi.card.v2', 'saakshi.card.v3']), id: z.string(), subject: z.string(),
  source: z.enum(['synthetic-rings-demo', 'synthetic-saakshi-demo']), issued_at: time, expires_at: time, head: digest,
  witness: envelope,
  assessment: z.enum(['clear', 'review', 'flagged']).default('clear'),
  review: z.enum(['continue', 'insufficient']).nullable().default(null),
  tested: z.object({
    id: z.literal('csv-repair'),
    passed: z.number().int().positive(),
    total: z.number().int().positive(),
  }).refine((data) => data.passed === data.total && (data.total === 4 || data.total === 6)).nullable(),
  observed: z.array(z.literal('workflow-repair')).max(1),
  inferred: z.array(z.literal('data-cleaning')).max(1),
  policy: z.literal('saakshi.evidence.v2').optional(),
  runtime_digest: digest.optional(),
  judge: envelope.nullable().optional(),
  runner: envelope.optional(),
})
const statusSchema = z.object({ id: z.string(), status: z.enum(['active', 'revoked']) })

export type VerifiedCard = {
  card: z.infer<typeof cardSchema>
  witnessedAt: string
  judgeSuite?: string
  runner?: { attempted: number; succeeded: number }
  status: 'active' | 'revoked' | 'expired' | 'unavailable'
}

function bytes(encoded: string) {
  return Uint8Array.from(atob(encoded.replace(/-/g, '+').replace(/_/g, '/')), (char) => char.charCodeAt(0))
}

async function open(signed: z.infer<typeof envelope>, trusted: z.infer<typeof key>) {
  if (signed.kid !== trusted.kid) throw new Error('Unknown signing key.')
  const payload = bytes(signed.payload)
  const publicKey = await crypto.subtle.importKey('raw', bytes(trusted.public_key), 'Ed25519', false, ['verify'])
  if (!await crypto.subtle.verify('Ed25519', publicKey, bytes(signed.signature), payload)) {
    throw new Error('The signature check failed. The card may have changed.')
  }
  return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(payload))
}

export async function verifyCard(id: string, signal: AbortSignal, edited = false): Promise<VerifiedCard> {
  if (!globalThis.crypto?.subtle) throw new Error('Verification requires HTTPS or localhost and a browser with WebCrypto.')
  const path = '/cards/' + encodeURIComponent(id)
  const [rawCard, rawTrust] = await Promise.all([api<unknown>(path, undefined, signal), api<unknown>('/trust', undefined, signal)])
  const trust = z.object({ issuer: key, witness: key, judge: key.optional(), runner: key.optional() }).parse(rawTrust)
  const roles = Object.values(trust)
  if (new Set(roles.map((role) => role.kid)).size !== roles.length ||
      new Set(roles.map((role) => role.public_key)).size !== roles.length) {
    throw new Error('Signing roles must use distinct keys.')
  }
  const signed = envelope.parse(rawCard)
  if (edited) {
    const payload = JSON.parse(new TextDecoder().decode(bytes(signed.payload)))
    payload.subject = 'Edited demo candidate'
    signed.payload = btoa(JSON.stringify(payload)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
  }
  const card = cardSchema.parse(await open(signed, trust.issuer))
  const witness = witnessSchema.parse(await open(card.witness, trust.witness))
  const issued = Date.parse(card.issued_at)
  const expires = Date.parse(card.expires_at)
  const witnessed = Date.parse(witness.observed_at)
  if (card.id !== id || witness.head !== card.head || witnessed > issued || issued > Date.now() + 60_000 || expires <= issued) {
    throw new Error('The card, witness receipt or validity dates do not match.')
  }
  let judgeSuite: string | undefined
  if (card.schema !== 'saakshi.card.v1') {
    if (!card.policy || !card.runtime_digest || witness.runtime_digest !== card.runtime_digest) {
      throw new Error('The source observation does not match the witness receipt.')
    }
    if (card.tested) {
      if (!card.judge || !trust.judge || card.review === 'insufficient' || card.assessment === 'flagged') {
        throw new Error('The tested claim is missing an eligible judge receipt.')
      }
      const result = judgeSchema.parse(await open(card.judge, trust.judge))
      if (result.head !== card.head || result.skill !== card.tested.id ||
          result.passed !== card.tested.passed || result.total !== card.tested.total) {
        throw new Error('The judge receipt does not match the tested claim.')
      }
      judgeSuite = result.suite
    } else if (card.judge || card.observed.length || card.inferred.length || card.review !== 'insufficient') {
      throw new Error('The assessment contains unsupported skill claims.')
    }
  }
  let runner: VerifiedCard['runner']
  if (card.schema === 'saakshi.card.v3') {
    if (!card.runner || !trust.runner) throw new Error('The card is missing a verifiable local runner receipt.')
    const source = runnerSchema.parse(await open(card.runner, trust.runner))
    if (source.head !== card.head || source.runtime_digest !== card.runtime_digest ||
        Date.parse(source.observed_at) > witnessed || source.succeeded > source.attempted) {
      throw new Error('The local runner receipt does not match the witnessed evidence.')
    }
    runner = { attempted: source.attempted, succeeded: source.succeeded }
  }

  let status: VerifiedCard['status'] = expires <= Date.now() ? 'expired' : 'unavailable'
  if (status !== 'expired') {
    try {
      const live = statusSchema.parse(await api<unknown>(path + '/status', undefined, signal))
      if (live.id === id) status = live.status
    } catch (error) {
      if (signal.aborted) throw error
    }
  }
  return { card, witnessedAt: witness.observed_at, status, judgeSuite, runner }
}
