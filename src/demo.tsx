import { useEffect, useState, type FormEvent } from 'react'
import { ArrowRight, ArrowUpRight, KeyRound } from 'lucide-react'
import { api, personas, type Assessment, type Persona } from './api'
import { Footer, Header } from './shell'

type Field = 'name' | 'college'
type Invite = { id: string; code: string; employer: string }
type Disclosure = { employer: string; card_id: string; fields: Partial<Record<Field, string>> }

export function InviteForm({ sessionId }: { sessionId: string }) {
  const [employer, setEmployer] = useState('Example Employer A')
  const [fields, setFields] = useState<Field[]>(['name', 'college'])
  const [invite, setInvite] = useState<Invite>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function create(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      setInvite(await api<Invite>('/sessions/' + sessionId + '/invite', { employer, fields }))
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Invitation unavailable.')
    } finally {
      setBusy(false)
    }
  }

  return <details className="invite-panel">
    <summary>Reveal identity to one employer</summary>
    <p>Choose the synthetic identity fields to share. The employer needs the private access code to open the invitation once.</p>
    <form className="invite-form" onSubmit={create}>
      <label>Demo employer<select value={employer} onChange={(event) => setEmployer(event.target.value)}>
        <option>Example Employer A</option><option>Example Employer B</option>
      </select></label>
      <div className="action-row">
        {(['name', 'college'] as const).map((field) => <label className="checkbox" key={field}>
          <input type="checkbox" checked={fields.includes(field)} onChange={(event) => setFields(
            event.target.checked ? [...fields, field] : fields.filter((item) => item !== field),
          )} /> {field === 'name' ? 'Name' : 'College'}
        </label>)}
      </div>
      <button disabled={!fields.length || busy} className="secondary">Create private invitation <KeyRound size={16} /></button>
    </form>
    {error && <p className="fault" role="alert">{error}</p>}
    {invite && <div className="invitation" role="status">
      <b>Private invitation for {invite.employer}</b>
      <label>Access code<input aria-label="Access code" readOnly value={invite.code} onFocus={(event) => event.target.select()} /></label>
      <a className="secondary" href={'/reveal/' + invite.id} target="_blank" rel="noreferrer">Open private invitation <ArrowUpRight size={16} /></a>
      <p>Send the access code separately. It expires after 15 minutes.</p>
    </div>}
  </details>
}

export function Reveal({ id }: { id?: string }) {
  const [code, setCode] = useState('')
  const [disclosure, setDisclosure] = useState<Disclosure>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function redeem(event: FormEvent) {
    event.preventDefault()
    if (!id) return
    setBusy(true)
    setError('')
    try {
      setDisclosure(await api<Disclosure>('/reveals/' + encodeURIComponent(id), { code: code.trim() }))
      setCode('')
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The invitation could not be opened.')
    } finally {
      setBusy(false)
    }
  }

  return <><Header /><main className="workspace verify-workspace">
    <div className="workspace-heading"><h1>Private disclosure<span>.</span></h1></div>
    <section className="panel verify-entry">
      {disclosure ? <>
        <h2>{disclosure.employer}</h2>
        <dl className="disclosed-fields">
          {disclosure.fields.name && <div><dt>Name</dt><dd>{disclosure.fields.name}</dd></div>}
          {disclosure.fields.college && <div><dt>College</dt><dd>{disclosure.fields.college}</dd></div>}
        </dl>
        <p>Synthetic identity shared in this one-time view.</p>
        <a className="secondary private-link" href={'/verify/' + disclosure.card_id}>Open public skill card <ArrowRight size={17} /></a>
      </> : <>
        <h2>Open employer invitation</h2><p>Enter the access code sent separately by the candidate.</p>
        <form onSubmit={redeem}>
          <label>Access code<input required autoComplete="off" spellCheck={false} value={code} onChange={(event) => setCode(event.target.value)} /></label>
          <button disabled={busy} className="primary">Show disclosed fields <ArrowRight size={17} /></button>
        </form>
        {error && <p role="alert" className="fault">{error}</p>}
      </>}
    </section><Footer />
  </main></>
}

type FixtureMetrics = {
  correct: number
  total: number
  false_positives: number
  clean_total: number
  rows: { persona: Persona; expected: Assessment; result: Assessment }[]
}
const assessments = { clear: 'Clear', review: 'Needs review', flagged: 'Flagged' }
const outcomes = ['clear', 'review', 'flagged'] as const

type EvaluationScore = {
  version: string
  total: number
  correct: number
  false_positives: number
  clean_total: number
  flagged_correct: number
  scripted_to_review: number
  scripted_cleared: number
  scripted_total: number
  review_cleared: number
  matrix: Record<Assessment, Record<Assessment, number>>
  rows: {
    id: string; title: string; expected: Assessment; result: Assessment; rationale: string; agent_reason: string
    runner?: { coverage: string; attempted: number; succeeded: number }
  }[]
}
type HeldOutMetrics = EvaluationScore & {
  baseline: EvaluationScore
  regression: EvaluationScore
  previous_baseline: EvaluationScore
  simulated_reference: EvaluationScore
  evaluated_at?: string
}

function rate(count: number, total: number) {
  return new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 1 }).format(count / total)
}

function HeldOutEvaluation() {
  const [report, setReport] = useState<HeldOutMetrics>()
  const [error, setError] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    api<HeldOutMetrics>('/demo/held-out', undefined, controller.signal).then(setReport)
      .catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [])

  return <section className="panel metrics-section">
    <h2>Held-out evaluation</h2>
    {error && <p role="alert">The held-out evaluation is unavailable.</p>}
    {!report && !error && <p role="status">Running held-out scenarios…</p>}
    {report && <>
      <p>{report.total} new synthetic sessions. A separate local process executed the available CSV jobs. Reference decisions were withheld from the agent.</p>
      <div className="metric-grid">
        <div><strong>{rate(report.correct, report.total)}</strong><span>Exact accuracy · {report.correct}/{report.total} decisions</span></div>
        <div><strong>{rate(report.false_positives, report.clean_total)}</strong><span>False positives · {report.false_positives}/{report.clean_total} clean sessions sent to review or flagged</span></div>
        <div><strong>{report.scripted_cleared}/{report.scripted_total}</strong><span>Expected flags cleared without review</span></div>
      </div>
      <p>Of the {report.scripted_total} expected flags, the agent flagged {report.flagged_correct} and referred {report.scripted_to_review} to human review. From the expected-review group, it cleared {report.review_cleared}.</p>
      <table className="fixture-table">
        <caption>Fresh cases and historical reference results</caption>
        <thead><tr><th scope="col">Dataset</th><th scope="col">Reference</th><th scope="col">Result</th></tr></thead>
        <tbody>
          <tr><th scope="row">Fresh local runner</th><td>{report.baseline.correct}/{report.baseline.total} trace only</td><td>{report.correct}/{report.total} with runner</td></tr>
          <tr><th scope="row">Earlier v2</th><td>Simulated receipts</td><td>{report.simulated_reference.correct}/{report.simulated_reference.total}</td></tr>
          <tr><th scope="row">v1 regression</th><td>{report.previous_baseline.correct}/{report.previous_baseline.total}</td><td>{report.regression.correct}/{report.regression.total}</td></tr>
        </tbody>
      </table>
      <table className="fixture-table">
        <caption>Reference decision vs. agent decision</caption>
        <thead><tr><th scope="col">Expected</th>{outcomes.map((result) => <th scope="col" key={result}>{assessments[result]}</th>)}</tr></thead>
        <tbody>{outcomes.map((expected) => <tr key={expected}><th scope="row">{assessments[expected]}</th>
          {outcomes.map((result) => <td key={result}>{report.matrix[expected][result]}</td>)}
        </tr>)}</tbody>
      </table>
      <details className="evaluation-cases">
        <summary>Inspect all {report.total} decisions</summary>
        <ol className="scenario-list">
          {report.rows.map((row) => <li key={row.id}>
            <b>{row.id} · {row.title}</b>
            <span className={row.expected === row.result ? 'outcome-match' : 'outcome-miss'}>
              Expected {assessments[row.expected].toLowerCase()} · Agent: {assessments[row.result].toLowerCase()}
            </span>
            <p><strong>Reference:</strong> {row.rationale}</p>
            <p><strong>Agent:</strong> {row.agent_reason}</p>
            <p><strong>Local runner:</strong> {row.runner ? `${row.runner.succeeded}/${row.runner.attempted} successes · ${row.runner.coverage} scope` : 'No observation available'}</p>
          </li>)}
        </ol>
      </details>
      <p className="evaluation-note">The v1 regression cases have no separate runner observations. In that set, the current agent referred {report.regression.scripted_to_review} of {report.regression.scripted_total} scripted scenarios to review and cleared {report.regression.scripted_cleared}.</p>
      <p className="evaluation-note">These results measure this synthetic set. Some cases require context the recorded trace cannot establish.</p>
      {report.evaluated_at && <p className="evaluation-note">Run at service startup · <time dateTime={report.evaluated_at}>{new Date(report.evaluated_at).toLocaleString()}</time></p>}
    </>}
  </section>
}

export function DemoMetrics() {
  const [metrics, setMetrics] = useState<FixtureMetrics>()
  const [error, setError] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    api<FixtureMetrics>('/demo/metrics', undefined, controller.signal).then(setMetrics)
      .catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [])

  return <><Header /><main className="workspace verify-workspace">
    <div className="workspace-heading"><h1>Demo metrics<span>.</span></h1></div>
    <section className="panel">
      <h2>Evidence validation</h2>
      {error && <p role="alert">Validation metrics are unavailable.</p>}
      {!metrics && !error && <p role="status">Running labeled fixtures…</p>}
      {metrics && <>
        <div className="metric-grid">
          <div><strong>{metrics.correct}/{metrics.total}</strong><span>Correct validation decisions</span></div>
          <div><strong>{metrics.false_positives}/{metrics.clean_total}</strong><span>Clean fixtures unnecessarily flagged or reviewed</span></div>
        </div>
        <table className="fixture-table">
          <thead><tr><th>Persona</th><th>Expected</th><th>Agent result</th></tr></thead>
          <tbody>{metrics.rows.map((row) => <tr key={row.persona}><th scope="row">{personas[row.persona]}</th><td>{assessments[row.expected]}</td><td>{assessments[row.result]}</td></tr>)}</tbody>
        </table>
        <p>Three hand-built fixtures. These results measure fixture agreement only.</p>
      </>}
    </section>
    <HeldOutEvaluation />
    <section className="panel metrics-section">
      <h2>Verification and disclosure</h2>
      <p>Ask a first-time reviewer to open a card, identify the tested result and its limits, then click <strong>Finish timed check</strong>. The verifier reports elapsed seconds against the 60-second target.</p>
      <dl className="disclosed-fields">
        <div><dt>Public card</dt><dd>Pseudonym, assessment, selected skills, evidence digest, witness receipt, and validity dates.</dd></div>
        <div><dt>Private invitation</dt><dd>Only the selected synthetic name and/or college. One employer is assigned per card.</dd></div>
      </dl>
    </section><Footer />
  </main></>
}
