import * as Dialog from '@radix-ui/react-dialog'
import { ArrowDown, ArrowRight, ArrowUpRight, Check, ChevronRight, Cpu, Fingerprint, FlaskConical, Link, LockKeyhole, ScanLine, ShieldCheck, Sparkles, Terminal, X } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { QRCodeSVG } from 'qrcode.react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  api,
  ApiError,
  personas,
  type AgentAnswer,
  type AmountRule,
  type HeaderMode,
  type Persona,
  type RepairPreview,
  type RowPolicy,
  type Session,
} from './api'
import { InviteForm } from './demo'
import { Footer, Header } from './shell'

const storageKey = 'saakshi.local-session'
const requested = new URLSearchParams(location.search).get('persona')
const requestedPersona = requested && Object.hasOwn(personas, requested) ? requested as Persona : null
const personaStorageKey = (persona: Persona) => `${storageKey}.${persona}`
const resumeKey = requestedPersona ? personaStorageKey(requestedPersona) : storageKey
const missionMeta: Record<Persona, { tag: string; tone: 'clear' | 'review' | 'flagged'; summary: string }> = {
  genuine: {
    tag: 'CLEAR',
    tone: 'clear',
    summary: 'Corroborated run → 216-config repair → Signed skill card.',
  },
  padded: {
    tag: 'REVIEW',
    tone: 'review',
    summary: 'Unexplained idle interval → Human review gate → Exclude & test.',
  },
  scripted: {
    tag: 'FLAGGED',
    tone: 'flagged',
    summary: '8 claimed runs, 0 dispatched → Contradiction hold → Zero-skill card.',
  },
}
const steps = ['Consent', 'Evidence', 'Repair', 'Skill card']
const stageIndex = { capture: 1, review: 2, challenge: 2, preview: 3, issued: 3 }

type RepairFields = {
  input_path: string
  header_mode: HeaderMode
  trim_items: boolean
  row_policy: RowPolicy
  amount_rule: AmountRule
}

const headerLabels: Record<HeaderMode, string> = {
  strict: 'Exact match (item, amount)',
  case_insensitive: 'Trim & ignore header case',
  remap_sku: 'Remap sku, cost -> item, amount',
}
const amountLabels: Record<AmountRule, string> = {
  nonnegative: 'Allow zero & positive (>= 0)',
  positive: 'Strictly positive (> 0)',
  allow_negative: 'Allow negative amounts',
}

function RepairForm({ session, busy, submit }: {
  session: Session
  busy: boolean
  submit: (fields: RepairFields) => void
}) {
  const challenge = session.challenge!
  const [path, setPath] = useState(challenge.broken_path)
  const [headerMode, setHeaderMode] = useState<HeaderMode>('strict')
  const [trimItems, setTrimItems] = useState(false)
  const [policy, setPolicy] = useState<RowPolicy>('stop')
  const [amountRule, setAmountRule] = useState<AmountRule>('positive')
  const [preview, setPreview] = useState<RepairPreview>()
  const remaining = Math.max(0, challenge.max_attempts - session.attempts)

  useEffect(() => {
    const controller = new AbortController()
    api<RepairPreview>(
      '/sessions/' + session.id + '/preview-repair',
      { input_path: path, header_mode: headerMode, trim_items: trimItems, row_policy: policy, amount_rule: amountRule },
      controller.signal,
    ).then(setPreview).catch(() => {})
    return () => controller.abort()
  }, [session.id, path, headerMode, trimItems, policy, amountRule])

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    submit({ input_path: path, header_mode: headerMode, trim_items: trimItems, row_policy: policy, amount_rule: amountRule })
  }

  const pipelineNodes = [
    { label: 'Source', value: path === challenge.available_path ? 'active' : 'warn' },
    { label: 'Header', value: headerMode === 'strict' ? 'strict' : headerMode === 'case_insensitive' ? 'flex' : 'remap' },
    { label: 'Trim', value: trimItems ? 'on' : 'off' },
    { label: 'Invalid', value: policy },
    { label: 'Bounds', value: amountRule === 'nonnegative' ? '>=0' : amountRule === 'positive' ? '>0' : 'any' },
  ]

  function applyFailingPreset() {
    setPath(challenge.broken_path)
    setHeaderMode('strict')
    setTrimItems(false)
    setPolicy('stop')
    setAmountRule('positive')
  }

  function applyWorkingPreset() {
    setPath(challenge.available_path)
    setHeaderMode('case_insensitive')
    setTrimItems(true)
    setPolicy('skip')
    setAmountRule('nonnegative')
  }

  return <form onSubmit={onSubmit} className="repair">
    <div className="fault"><span>INPUT ERROR</span><code>{challenge.broken_path}</code> was not found. {challenge.combinations ? `${challenge.combinations} pipeline configs · ${remaining} tries.` : ''}</div>
    <p>Active input: <code>{challenge.available_path}</code>. Clean CSV rows so headers tolerate case/spaces, item names are trimmed, valid zero-amount rows stay, and invalid or negative rows are isolated.</p>
    <div className="demo-presets" aria-label="Demo presets">
      <span>Demo shortcuts:</span>
      <button type="button" className="chip-demo" disabled={busy || !remaining} onClick={applyFailingPreset}>Load broken config</button>
      <button type="button" className="chip-demo chip-demo-pass" disabled={busy || !remaining} onClick={applyWorkingPreset}>Load working fix (6/6)</button>
    </div>
    <div className="mini-pipeline" aria-label="Pipeline configuration summary">
      {pipelineNodes.map((node) => (
        <span key={node.label}><small>{node.label}</small><b>{node.value}</b></span>
      ))}
    </div>
    <div className="fields">
      <label>Input mapping<select value={path} onChange={(event) => setPath(event.target.value)}>
        {challenge.options.map((option) => <option key={option}>{option}</option>)}
      </select></label>
      <label>Header matching<select value={headerMode} onChange={(event) => setHeaderMode(event.target.value as HeaderMode)}>
        {(challenge.header_modes ?? ['strict', 'case_insensitive', 'remap_sku']).map((mode) => (
          <option key={mode} value={mode}>{headerLabels[mode]}</option>
        ))}
      </select></label>
      <label>Invalid rows<select value={policy} onChange={(event) => setPolicy(event.target.value as RowPolicy)}>
        <option value="stop">Stop the workflow</option><option value="keep">Keep the row</option><option value="skip">Skip the row</option>
      </select></label>
      <label>Amount rule<select value={amountRule} onChange={(event) => setAmountRule(event.target.value as AmountRule)}>
        {(challenge.amount_rules ?? ['nonnegative', 'positive', 'allow_negative']).map((rule) => (
          <option key={rule} value={rule}>{amountLabels[rule]}</option>
        ))}
      </select></label>
    </div>
    <label className="checkbox"><input type="checkbox" checked={trimItems} onChange={(event) => setTrimItems(event.target.checked)} /> Trim leading and trailing whitespace on items and amounts</label>
    {challenge.preview_sample && <div className="preview-box" aria-live="polite">
      <div className="preview-head"><strong>Live dry-run preview</strong><span>Visible sample only · hidden cases stay sealed</span></div>
      <div className="preview-grid">
        <pre>{challenge.preview_sample.trim()}</pre>
        <div>
          {preview?.ok ? (
            preview.rows.length ? <table className="preview-table">
              <thead><tr><th>item</th><th>amount</th></tr></thead>
              <tbody>{preview.rows.map(([item, amount], idx) => <tr key={idx}><td><code>{JSON.stringify(item)}</code></td><td><code>{String(amount)}</code></td></tr>)}</tbody>
            </table> : <p className="muted">0 rows emitted.</p>
          ) : <p className="fault">{preview?.error ?? 'Checking sample…'}</p>}
        </div>
      </div>
    </div>}
    {session.verdict && <div role="status" className="fault">
      <strong>{session.verdict.passed}/{session.verdict.total} cases passed.</strong>{' '}
      {session.verdict.hint ?? (remaining ? 'Review your pipeline settings against the preview.' : 'Start a new session to try again.')}
      {!!session.verdict.failed_categories?.length && <div className="category-tags">
        {session.verdict.failed_categories.map((cat) => <code key={cat}>{cat}</code>)}
      </div>}
    </div>}
    <div className="action-row"><button className="primary" disabled={busy || !remaining}>Run hidden tests <ArrowRight size={17} /></button>
      {!remaining && <button type="button" className="secondary" disabled={busy} onClick={() => { localStorage.removeItem(personaStorageKey(session.persona ?? 'genuine')); location.assign('/studio?persona=' + (session.persona ?? 'genuine')) }}>Reset demo session</button>}
      <span className="muted">{remaining} {remaining === 1 ? 'attempt' : 'attempts'} left</span></div>
  </form>
}

function AskAgentPanel({ session }: { session: Session }) {
  const [question, setQuestion] = useState('')
  const [lang, setLang] = useState<'en' | 'mr' | 'hi'>('en')
  const [answer, setAnswer] = useState<AgentAnswer>()
  const [asking, setAsking] = useState(false)
  const [askError, setAskError] = useState('')

  async function ask(text: string, targetLang = lang) {
    const clean = text.trim()
    if (!clean || asking) return
    setAsking(true)
    setAskError('')
    try {
      setAnswer(await api<AgentAnswer>('/sessions/' + session.id + '/ask', { question: clean, language: targetLang }))
    } catch (failure) {
      setAskError(failure instanceof Error ? failure.message : 'Agent unavailable.')
    } finally {
      setAsking(false)
    }
  }

  return <details className="ask-panel" open>
    <summary><Terminal size={14} /> Interrogate agent</summary>
    <div className="ask-toolbar">
      <div className="ask-chips">
        {['Why this decision?', 'What would change it?', 'Limits of this proof?'].map((prompt) => (
          <button key={prompt} type="button" className="chip-button" disabled={asking} onClick={() => { setQuestion(prompt); ask(prompt) }}>{prompt}</button>
        ))}
      </div>
      <select aria-label="Agent reply language" className="lang-mini" value={lang} onChange={(event) => {
        const next = event.target.value as 'en' | 'mr' | 'hi'
        setLang(next)
        if (question.trim()) ask(question, next)
      }}>
        <option value="en">EN</option><option value="mr">मराठी</option><option value="hi">हिन्दी</option>
      </select>
    </div>
    <form className="ask-form" onSubmit={(event) => { event.preventDefault(); ask(question) }}>
      <input aria-label="Ask the agent about this session" maxLength={300} value={question}
        onChange={(event) => setQuestion(event.target.value)} placeholder="Ask why, counterfactuals, or limits…" />
      <button type="submit" className="ask-send" disabled={asking || !question.trim()}>{asking ? '…' : 'Send'}</button>
    </form>
    {askError && <p className="ask-error" role="alert">{askError}</p>}
    {answer && <div className="ask-answer" role="status">
      <p>{answer.answer}</p>
      <div className="agent-badge">
        <Sparkles size={12} /> {answer.llm_used ? `${answer.provider.toUpperCase()} (${answer.model}) · GUARDRAIL PASS` : 'LOCAL POLICY FALLBACK'}
        {answer.guardrail_fallback && <span> · safe fallback</span>}
      </div>
    </div>}
  </details>
}

function Share({ id }: { id: string }) {
  const [copied, setCopied] = useState(false)
  const [copyFailed, setCopyFailed] = useState(false)
  const path = '/verify/' + id
  const url = new URL(path, location.origin).href
  return <div className="action-row share">
    <a className="primary" href={path} target="_blank" rel="noopener noreferrer">Open verification <ArrowUpRight size={17} /></a>
    <Dialog.Root>
      <Dialog.Trigger asChild><button className="secondary"><ScanLine size={17} /> Share card</button></Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="dialog">
          <Dialog.Close className="icon-button" aria-label="Close share dialog"><X size={19} /></Dialog.Close>
          <Dialog.Title>Share your skill card</Dialog.Title>
          <Dialog.Description>Anyone with this link can view the disclosed card and check its validity.</Dialog.Description>
          <div className="qr"><QRCodeSVG value={url} size={160} marginSize={2} title="Skill card verification link" /></div>
          <input aria-label="Verification link" value={url} readOnly onFocus={(event) => event.target.select()} />
          <button className="secondary" onClick={async () => {
            try { await navigator.clipboard.writeText(url); setCopied(true); setCopyFailed(false) }
            catch { setCopyFailed(true) }
          }}><Link size={16} /> {copied ? 'Copied' : 'Copy link'}</button>
          {copyFailed && <p role="status">Select and copy the link above.</p>}
          {['localhost', '127.0.0.1'].includes(location.hostname) && <small>The local link opens on this computer.</small>}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  </div>
}

function RevokeCard({ busy, revoke }: { busy: boolean; revoke: () => void }) {
  return <Dialog.Root>
    <Dialog.Trigger asChild><button className="text-button" disabled={busy}>Revoke card</button></Dialog.Trigger>
    <Dialog.Portal>
      <Dialog.Overlay className="overlay" />
      <Dialog.Content className="dialog">
        <Dialog.Title>Revoke this card?</Dialog.Title>
        <Dialog.Description>The public record will show as revoked, and any unused identity invitation will stop working.</Dialog.Description>
        <div className="action-row">
          <Dialog.Close asChild><button className="secondary">Keep card active</button></Dialog.Close>
          <Dialog.Close asChild><button className="primary" onClick={revoke}>Confirm revocation</button></Dialog.Close>
        </div>
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>
}

export function Studio() {
  const [session, setSession] = useState<Session | null>(null)
  const [consent, setConsent] = useState(false)
  const [persona, setPersona] = useState<Persona>(requestedPersona ?? 'genuine')
  const [includeInferred, setIncludeInferred] = useState(false)
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(() => Boolean(localStorage.getItem(resumeKey)))
  const [error, setError] = useState('')
  const reducedMotion = useReducedMotion()
  const heading = useRef<HTMLHeadingElement>(null)
  const inFlight = useRef(false)
  const pendingRepair = useRef<(RepairFields & { attempt_id: string }) | null>(null)
  const stage = session ? stageIndex[session.stage] : 0

  useEffect(() => {
    const id = localStorage.getItem(resumeKey)
    if (!id) return
    const controller = new AbortController()
    api<Session>('/sessions/' + id, undefined, controller.signal)
      .then(setSession)
      .catch((failure) => {
        if (controller.signal.aborted) return
        if (failure instanceof ApiError && failure.status === 404) localStorage.removeItem(resumeKey)
        else setError('Saved progress is unavailable. Reload to retry the connection.')
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [])

  async function action(path: string, body: object) {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setError('')
    try {
      const updated = await api<Session>(path, body)
      localStorage.setItem(storageKey, updated.id)
      localStorage.setItem(personaStorageKey(updated.persona ?? persona), updated.id)
      setSession(updated)
      if (session?.stage !== updated.stage) {
        requestAnimationFrame(() => heading.current?.focus({ preventScroll: true }))
      }
      return updated
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : 'Studio could not reach the local service. Try again.')
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }

  function restart() {
    if (session) {
      if (localStorage.getItem(storageKey) === session.id) localStorage.removeItem(storageKey)
      const lane = personaStorageKey(session.persona ?? persona)
      if (localStorage.getItem(lane) === session.id) localStorage.removeItem(lane)
    }
    pendingRepair.current = null
    setSession(null)
    setConsent(false)
    setIncludeInferred(false)
    setError('')
  }

  const base = '/sessions/' + session?.id
  const title = ['Start with consent', 'Replay a work session', session?.stage === 'review' ? 'Human review' : 'Repair the workflow', session?.stage === 'issued' ? 'Your skill card' : 'Review your skill card'][stage]

  return <>
    <Header studio />
    <main className="workspace">
      <div className="workspace-heading">
        <div><div className="breadcrumb"><span>AGENT CONSOLE</span><ChevronRight size={12} /> Autonomous Proof of Work</div><h1>Agent Console<span>.</span></h1></div>
        <div className="track"><Fingerprint size={22} /><div><b>{session ? personas[session.persona ?? 'genuine'] : 'Choose a demo session'}</b><span>SYNTHETIC WORKFLOW</span></div></div>
      </div>
      <ol className="steps" aria-label="Session progress">
        {steps.map((step, index) => <li key={step} data-state={index < stage ? 'complete' : index === stage ? 'current' : 'pending'} aria-current={index === stage ? 'step' : undefined}>
          <span>{index < stage ? <Check size={14} /> : '0' + (index + 1)}</span>{index === 2 && session?.assessment && session.assessment.status !== 'clear' && session.stage !== 'challenge' && session.review !== 'continue' ? 'Review' : step}
        </li>)}
      </ol>

      <div className="work-grid">
        <motion.section className="panel action-panel" key={session?.stage ?? 'consent'}
          initial={reducedMotion ? false : { opacity: .65, y: 5 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .2 }}
          aria-labelledby="current-step" aria-busy={busy || loading}>
          <div className="panel-kicker"><span className="panel-icon"><LockKeyhole size={18} /></span> CURRENT STEP</div>
          <h2 id="current-step" tabIndex={-1} ref={heading}>{title}</h2>
          {busy && <p className="work-status" role="status">Working on your session…</p>}
          {loading ? <p role="status">Restoring your workspace…</p> : <>
            {!session && <>
              <p>Select a synthetic mission to dispatch. Nothing records until you grant explicit consent.</p>
              <div className="persona-cards" role="radiogroup" aria-label="Demo mission">
                {(Object.entries(personas) as [Persona, string][]).map(([value, label]) => {
                  const meta = missionMeta[value]
                  const active = persona === value
                  return <button
                    key={value}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    className="persona-card"
                    data-tone={meta.tone}
                    data-active={active}
                    onClick={() => setPersona(value)}
                  >
                    <span className="persona-card-top"><b>{label}</b><small>{meta.tag}</small></span>
                    <span className="persona-card-desc">{meta.summary}</span>
                  </button>
                })}
              </div>
              <label className="checkbox"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} /> I consent to record this synthetic session locally.</label>
              <button disabled={!consent || busy} className="primary" onClick={() => action('/sessions', { consent: true, persona })}>Dispatch agent run <ArrowRight size={17} /></button>
            </>}
            {session?.stage === 'capture' && <>
              <p>Next, replay the <strong>{personas[session.persona ?? 'genuine']}</strong> work session. Saakshi will check the activity log against the local CSV runner to see if the work actually executed.</p>
              <button className="primary" disabled={busy} onClick={() => action(base + '/capture', {})}>Check work logs <ArrowRight size={17} /></button>
            </>}
            {session?.stage === 'review' && <>
              <p className="fault">{session.assessment?.status === 'flagged' ? 'Fake/mismatched logs detected: ' : 'Suspicious gap detected: '}{session.assessment?.reason}</p>
              <p className="review-note">{session.assessment?.status === 'flagged'
                ? 'Because the logs claim runs that never happened, the agent blocks the skill test. You can issue a signed report noting insufficient evidence.'
                : 'You are acting as the human reviewer. Choose whether to ignore the idle gap and let the candidate prove their skill, or reject for insufficient evidence.'}</p>
              <div className="action-row">
                {session.assessment?.status === 'review' && <button className="primary" disabled={busy} onClick={() => action(base + '/review', { outcome: 'continue' })}>Exclude idle time and test skill <ArrowRight size={17} /></button>}
                <button className="secondary" disabled={busy} onClick={() => action(base + '/review', { outcome: 'insufficient' })}>Record insufficient evidence</button>
              </div>
            </>}
            {session?.stage === 'challenge' && <RepairForm session={session} busy={busy} submit={async (fields) => {
              const pending = pendingRepair.current
              const sameRequest = pending
                && pending.input_path === fields.input_path
                && pending.header_mode === fields.header_mode
                && pending.trim_items === fields.trim_items
                && pending.row_policy === fields.row_policy
                && pending.amount_rule === fields.amount_rule
              const request = sameRequest ? pending : { ...fields, attempt_id: crypto.randomUUID() }
              pendingRepair.current = request
              if (await action(base + '/repair', request)) pendingRepair.current = null
            }} />}
            {session?.stage === 'preview' && <>
              {session.review === 'insufficient' ? <p>The signed assessment will record the flag or review outcome. There is no demonstrated skill to publish.</p> : <>
                <p><strong>{session.verdict?.passed}/{session.verdict?.total} hidden cases passed.</strong> Your public card will show CSV repair and observed workflow activity under a pseudonym.</p>
                <div className="issuer-preview"><LockKeyhole size={18} /><span><strong>Name and college hidden</strong><br />You can choose to share them later.</span></div>
                {session.decision?.claims.some((claim) => claim.skill === 'data-cleaning') &&
                  <label className="checkbox"><input type="checkbox" checked={includeInferred} onChange={(event) => setIncludeInferred(event.target.checked)} /> Include data cleaning as an inferred skill.</label>}
              </>}
              <div className="action-row"><button className="primary" disabled={busy} onClick={() => action(base + '/issue', { include_inferred: includeInferred })}>Issue signed card <ArrowRight size={17} /></button></div>
            </>}
            {session?.stage === 'issued' && <>
              <p>{session.revoked ? 'This card is revoked. The verifier will show its updated status.' : 'Your signed record is ready. Name, college and original files are excluded from the card.'}</p>
              {session.card_id && <Share id={session.card_id} />}
              {session.card_id && <a className="text-button edited-link" href={'/verify/' + session.card_id + '?demo=edited'} target="_blank" rel="noreferrer">Verify an edited copy <ArrowUpRight size={14} /></a>}
              {!session.revoked && <InviteForm sessionId={session.id} />}
              {!session.revoked && <RevokeCard busy={busy} revoke={() => action(base + '/revoke', {})} />}
            </>}
          </>}
          {error && <p role="alert" className="fault">{error}</p>}
        </motion.section>

        <aside className="panel trace agent-console">
          <div className="trace-title"><span className="console-icon"><Cpu size={17} /></span><div><h2>Agent console</h2><span className="console-sub">{session?.llm_status?.configured ? `${session.llm_status.provider.toUpperCase()} · ${session.llm_status.model}` : 'DETERMINISTIC POLICY CORE'}</span></div>
            <span className="trace-state" data-live={Boolean(session?.events.length)}><i /> {session?.events.length ? 'ACTIVE' : 'STANDBY'}</span>
          </div>
          {session?.events.length ? <>
            <div className="decision"><span><FlaskConical size={14} /> {session.decision ? 'TEST PLANNED' : 'EVIDENCE TRIAGE'}</span><b>{session.decision ? 'CSV pipeline repair' : session.assessment?.status === 'flagged' ? 'Claim held for review' : 'Human review required'}</b><p>{session.decision?.reason ?? session.assessment?.reason}</p></div>
            {session.brief && <div className="agent-brief">
              <div className="agent-badge"><Sparkles size={12} /> {session.brief.llm_used ? `${session.brief.provider.toUpperCase()} · GUARDRAIL PASS` : 'GROUNDED REVIEWER BRIEF'}</div>
              <p>{session.brief.summary}</p>
              <small><strong>Reviewer check:</strong> {session.brief.reviewer_question}</small>
            </div>}
            {!!session.agent_steps?.length && <details open>
              <summary>Execution pipeline ({session.agent_steps.length} tools)</summary>
              <ul className="agent-steps">
                {session.agent_steps.map((step) => <li key={step.tool} data-status={step.status}>
                  <i aria-hidden="true" />
                  <div><b>{step.label}</b><span>{step.summary}</span></div>
                </li>)}
              </ul>
            </details>}
            {session.decision && <details open>
              <summary>Claim ranking (Beta heuristic)</summary>
              <p className="ranking-note">Priority = importance × uncertainty. Only runnable probes can award skill.</p>
              <ul className="ranking-bars">{session.decision.claims.map((claim) => {
                const maxP = Math.max(...session.decision!.claims.map((item) => item.priority), 0.1)
                const pct = Math.min(100, Math.round((claim.priority / maxP) * 100))
                return <li key={claim.skill}>
                  <div><span>{claim.skill === 'csv-repair' ? 'CSV repair' : claim.skill === 'data-cleaning' ? 'Data cleaning' : claim.skill}</span><code>{claim.priority.toFixed(3)}</code></div>
                  <div className="bar-track"><i style={{ width: `${pct}%` }} data-runnable={Boolean(claim.template)} /></div>
                  <small>{claim.template ? 'Executable probe selected' : 'Inferred only (opt-in)'}</small>
                </li>
              })}</ul>
            </details>}
            {session.assessment?.policy && <details>
              <summary>Event trail &amp; counterfactuals</summary>
              <ol className="event-list">{session.events.map((event) => <li key={event.sequence}><span>{String(event.sequence).padStart(2, '0')}</span>{event.detail}</li>)}</ol>
              <ul className="finding-list">
                {session.assessment.findings?.map((finding) => <li key={finding.code}><code>{finding.code}</code>{finding.message}</li>)}
              </ul>
              {!!session.counterfactuals?.length && <div className="counterfactual-box">
                <strong>What would flip this decision?</strong>
                <ul>{session.counterfactuals.map((item, idx) => <li key={idx}><code>{item.finding}</code> → {item.target_status}: {item.change_needed}</li>)}</ul>
              </div>}
            </details>}
            <AskAgentPanel session={session} />
            <details><summary>Evidence head digest</summary><code>{session.events.at(-1)?.digest}</code></details>
          </> : <div className="trace-empty"><ArrowDown size={17} /><div><b>Agent standing by</b><p>Consent and replay a mission to watch the 6-tool pipeline, runner receipt, counterfactuals, and grounded AI brief populate live.</p></div></div>}
          <div className="trace-foot"><ShieldCheck size={14} /> Redacted input · LLM never awards skills.</div>
        </aside>
      </div>
      {session && <button className="text-button restart" disabled={busy} onClick={restart}>Start a new session</button>}
      <Footer />
    </main>
  </>
}
