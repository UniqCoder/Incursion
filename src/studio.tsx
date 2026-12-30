import * as Dialog from '@radix-ui/react-dialog'
import { ArrowDown, ArrowRight, ArrowUpRight, Check, ChevronRight, CircleHelp, Fingerprint, FlaskConical, GitBranch, Link, LockKeyhole, ScanLine, X } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { QRCodeSVG } from 'qrcode.react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, ApiError, personas, type Persona, type Session } from './api'
import { InviteForm } from './demo'
import { Footer, Header } from './shell'

const storageKey = 'saakshi.local-session'
const requested = new URLSearchParams(location.search).get('persona')
const requestedPersona = requested && Object.hasOwn(personas, requested) ? requested as Persona : null
const personaStorageKey = (persona: Persona) => `${storageKey}.${persona}`
const resumeKey = requestedPersona ? personaStorageKey(requestedPersona) : storageKey
const routeHint = {
  genuine: 'Watch the agent pick a repair and issue a skill card after you pass.',
  padded: 'See why an unexplained break is sent to a reviewer.',
  scripted: 'See a record held when the runner cannot corroborate its claimed results.',
}
const steps = ['Consent', 'Evidence', 'Repair', 'Skill card']
const stageIndex = { capture: 1, review: 2, challenge: 2, preview: 3, issued: 3 }

function RepairForm({ session, busy, submit }: {
  session: Session
  busy: boolean
  submit: (fields: { input_path: string; row_policy: string }) => void
}) {
  const challenge = session.challenge!
  const [path, setPath] = useState(challenge.broken_path)
  const [policy, setPolicy] = useState('stop')
  const remaining = Math.max(0, challenge.max_attempts - session.attempts)

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    submit({ input_path: path, row_policy: policy })
  }

  return <form onSubmit={onSubmit} className="repair">
    <div className="fault"><span>INPUT ERROR</span><code>{challenge.broken_path}</code> was not found.</div>
    <p>The input file is at <code>{challenge.available_path}</code>. Keep rows with a named item and a nonnegative whole-number amount, even when other rows are invalid.</p>
    <div className="fields">
      <label>Input mapping<select value={path} onChange={(event) => setPath(event.target.value)}>
        {challenge.options.map((option) => <option key={option}>{option}</option>)}
      </select></label>
      <label>Invalid rows<select value={policy} onChange={(event) => setPolicy(event.target.value)}>
        <option value="stop">Stop the workflow</option><option value="keep">Keep the row</option><option value="skip">Skip the row</option>
      </select></label>
    </div>
    {session.verdict && <div role="status" className="fault">
      {session.verdict.passed}/{session.verdict.total} cases passed. {remaining ? 'Check the mapping and invalid-row behavior.' : 'Start a new session to try again.'}
    </div>}
    <div className="action-row"><button className="primary" disabled={busy || !remaining}>Run hidden tests <ArrowRight size={17} /></button>
      <span className="muted">{remaining} {remaining === 1 ? 'attempt' : 'attempts'} left</span></div>
  </form>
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
  const pendingRepair = useRef<{ input_path: string; row_policy: string; attempt_id: string } | null>(null)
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
        <div><div className="breadcrumb"><span>WORKSPACE</span><ChevronRight size={12} /> Proof of work</div><h1>Evidence Studio<span>.</span></h1></div>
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
              <p>Choose a synthetic work session. Saakshi records the fixture’s workflow events in the local workspace after you opt in.</p>
              <label className="persona-select">Demo persona<select value={persona} onChange={(event) => setPersona(event.target.value as Persona)}>
                {Object.entries(personas).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select></label>
              <p className="persona-hint">{routeHint[persona]}</p>
              <label className="checkbox"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} /> I agree to record this demo session.</label>
              <button disabled={!consent || busy} className="primary" onClick={() => action('/sessions', { consent: true, persona })}>Start session <ArrowRight size={17} /></button>
            </>}
            {session?.stage === 'capture' && <>
              <p>Replay the {personas[session.persona ?? 'genuine'].toLowerCase()} fixture. Saakshi checks the event sequence before deciding whether to test a skill or request review.</p>
              <button className="primary" disabled={busy} onClick={() => action(base + '/capture', {})}>Replay workflow <ArrowRight size={17} /></button>
            </>}
            {session?.stage === 'review' && <>
              <p className="fault">{session.assessment?.status === 'flagged' ? 'Execution evidence flagged. ' : 'Uncertain evidence. '}{session.assessment?.reason}</p>
              <p className="review-note">Act as the demo reviewer. A review decision appears on the card.</p>
              <div className="action-row">
                {session.assessment?.status === 'review' && <button className="primary" disabled={busy} onClick={() => action(base + '/review', { outcome: 'continue' })}>Exclude idle time and test skill <ArrowRight size={17} /></button>}
                <button className="secondary" disabled={busy} onClick={() => action(base + '/review', { outcome: 'insufficient' })}>Record insufficient evidence</button>
              </div>
            </>}
            {session?.stage === 'challenge' && <RepairForm session={session} busy={busy} submit={async (fields) => {
              const pending = pendingRepair.current
              const request = pending?.input_path === fields.input_path && pending.row_policy === fields.row_policy
                ? pending : { ...fields, attempt_id: crypto.randomUUID() }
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

        <aside className="panel trace">
          <div className="trace-title"><span className="panel-icon"><GitBranch size={17} /></span><h2>Agent trace</h2>
            <span className="trace-state"><i /> {session?.events.length ? 'RECORDED' : 'STANDBY'}</span>
          </div>
          {session?.events.length ? <>
            <ol className="event-list">{session.events.map((event) => <li key={event.sequence}><span>{String(event.sequence).padStart(2, '0')}</span>{event.detail}</li>)}</ol>
            <div className="decision"><span><FlaskConical size={15} /> {session.decision ? 'TEST PLANNED' : 'EVIDENCE VALIDATION'}</span><b>{session.decision ? 'CSV repair' : session.assessment?.status === 'flagged' ? 'Claim held for review' : 'Human review required'}</b><p>{session.decision?.reason ?? session.assessment?.reason}</p></div>
            {session.assessment?.policy && <details open>
              <summary>Evidence policy and decision</summary>
              <p className="ranking-note">{session.assessment.runner
                ? `Local runner: ${session.assessment.runner.succeeded}/${session.assessment.runner.attempted} brokered jobs succeeded. Scope coverage: ${session.assessment.coverage}.`
                : `Demo runner coverage: ${session.assessment.coverage}.`}</p>
              <ul className="finding-list">
                {session.assessment.findings?.map((finding) => <li key={finding.code}><code>{finding.code}</code>{finding.message}</li>)}
              </ul>
              {session.decision?.probe && <p className="ranking-note"><strong>Repair will test:</strong> {session.decision.probe.checks.join(', ')}.</p>}
              <code>{session.assessment.policy}</code>
            </details>}
            {session.decision && <details>
              <summary>How the agent ranked claims</summary>
              <p className="ranking-note">Priority = importance × uncertainty. Only claims with a repair template can be tested.</p>
              <ul className="ranking">{session.decision.claims.map((claim) =>
                <li key={claim.skill}><span>{claim.skill === 'csv-repair' ? 'CSV repair' : 'Data cleaning'}</span>
                  <code>{claim.priority.toFixed(3)}</code>
                  <span>{claim.template ? 'Repair available' : 'Inferred only'}</span></li>,
              )}</ul>
            </details>}
            <details><summary>Evidence digest</summary><code>{session.events.at(-1)?.digest}</code></details>
          </> : <div className="trace-empty"><ArrowDown size={17} /><div><b>Waiting for workflow evidence</b><p>Recorded events and the agent’s next decision will appear here.</p></div></div>}
          <div className="trace-foot"><CircleHelp size={14} /> Each claim shows how it was supported.</div>
        </aside>
      </div>
      {session && <button className="text-button restart" disabled={busy} onClick={restart}>Start a new session</button>}
      <Footer />
    </main>
  </>
}
