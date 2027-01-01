import { ArrowRight, ArrowUpRight, BadgeCheck, Braces, Cpu, Fingerprint, GitBranch, LockKeyhole, ScanLine, ShieldCheck, Sparkles, Terminal } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { useReducedMotion } from 'motion/react'
import { modelName } from './api'
import { Footer, Header, useAgentStatus } from './shell'

const EvidenceScene = lazy(() => import('./EvidenceScene'))

const missions = [
  {
    id: 'genuine',
    tag: 'REAL WORKER',
    tone: 'clear',
    title: 'Genuine worker',
    flow: 'Logs match real runs → fixes broken CSV task (6/6) → earns a signed skill card.',
    cta: 'Try genuine flow',
  },
  {
    id: 'padded',
    tag: 'NEEDS REVIEW',
    tone: 'review',
    title: 'Padded profile',
    flow: 'Real work + suspicious idle gap → pauses for human review before allowing the test.',
    cta: 'Try padded flow',
  },
  {
    id: 'scripted',
    tag: 'FAKE BLOCKED',
    tone: 'flagged',
    title: 'Scripted fake',
    flow: 'Logs claim 8 jobs finished, but runner saw 0 → blocks skill card & flags mismatch.',
    cta: 'Try fake flow',
  },
]

const pipeline = [
  { code: '01', name: 'Opt-in', detail: 'User grants permission' },
  { code: '02', name: 'Read Logs', detail: 'Tamper-evident trace' },
  { code: '03', name: 'Cross-Check', detail: 'Did jobs actually run?' },
  { code: '04', name: 'Decide', detail: 'Clear, review, or block' },
  { code: '05', name: 'Live Fix', detail: 'Fix CSV bug (6 tests)' },
  { code: '06', name: 'Sign Card', detail: 'Hide name & college' },
  { code: '07', name: 'Verify', detail: 'Employer checks proof' },
]

const usps = [
  {
    icon: GitBranch,
    kicker: '1. DON’T TRUST LOGS ALONE',
    title: 'Catches fake activity automatically',
    body: 'Instead of trusting activity logs at face value, Saakshi checks a separate local runner to confirm those jobs actually executed (14/16 accuracy vs 5/16 for logs alone).',
  },
  {
    icon: ShieldCheck,
    kicker: '2. FAIR TO REAL WORKERS',
    title: 'Pauses instead of falsely accusing',
    body: 'If logs are incomplete or have an idle break, Saakshi does not auto-fail the candidate — it pauses for a human reviewer and explains what evidence is missing.',
  },
  {
    icon: Braces,
    kicker: '3. PROVE SKILL, NOT JUST HISTORY',
    title: 'Live 6-test CSV repair challenge',
    body: 'Even with clean logs, the candidate must fix a broken CSV workflow (headers, whitespace, invalid rows, bounds) with 216 possible configs before getting a card.',
  },
  {
    icon: Sparkles,
    kicker: '4. PRIVACY + SAFE AI',
    title: 'Name hidden + AI guardrail',
    body: 'Public cards hide name, college, and raw files; a 1-time code reveals identity to one employer. An optional AI model explains decisions in EN/MR/HI from redacted data only.',
  },
]

export function Landing() {
  const reducedMotion = useReducedMotion()
  const agent = useAgentStatus()
  const engineLabel = agent?.configured ? `${agent.provider.toUpperCase()} · ${modelName(agent.model)}` : 'DETERMINISTIC POLICY ENGINE'

  return <>
    <Header />
    <main className="workspace landing">
      <section className="agent-hero" aria-labelledby="landing-headline">
        <div className="agent-hero-copy">
          <p className="eyebrow"><span /> SAAKSHI AGENT SERVICE / RP-4</p>
          <h1 id="landing-headline">Verify the skill,<br className="headline-break" /> not <em>the claim.</em></h1>
          <p className="landing-summary">Think of Saakshi as a lie-detector + skill test for work logs. It checks if a candidate’s work actually ran, tests them with a live CSV fix, and issues a private skill card employers can verify.</p>
          <div className="landing-actions">
            <a className="primary" href="/studio">Launch Agent Console <ArrowUpRight size={19} /></a>
            <a className="landing-secondary" href="/metrics">View 14/16 benchmarks <ArrowRight size={17} /></a>
          </div>
          <div className="telemetry-row" aria-label="Agent runtime status">
            <span><Cpu size={13} /> {engineLabel}</span>
            <span><LockKeyhole size={13} /> 4× Ed25519 keys</span>
            <span><Terminal size={13} /> EN · मराठी · हिन्दी</span>
          </div>
        </div>

        <div className="proof-art">
          <div className="art-caption"><Fingerprint size={16} /> AUTONOMOUS VERIFICATION PIPELINE</div>
          <div className="art-telemetry">
            <span>POLICY v2</span>
            <span>SCOPE: local-csv</span>
            <span>GUARDRAIL: ON</span>
          </div>
          <Suspense fallback={null}><EvidenceScene stage={3} reducedMotion={Boolean(reducedMotion)} /></Suspense>
          <div className="sample-card" aria-label="Example skill card">
            <div className="sample-top"><span><BadgeCheck size={17} /> Signed dossier</span><small>EXAMPLE</small></div>
            <h2>CSV pipeline<br />repair</h2>
            <div className="sample-bottom"><div><strong>6/6</strong><span>Hidden cases passed</span></div><span className="sample-private"><LockKeyhole size={13} /> Identity hidden</span></div>
          </div>
        </div>
      </section>

      <section className="dispatch-section" aria-labelledby="dispatch-heading">
        <div className="landing-section-heading">
          <div>
            <p className="section-kicker">LIVE AGENT DISPATCH</p>
            <h2 id="dispatch-heading">Run a mission in 30 seconds</h2>
          </div>
          <a className="landing-secondary" href="/verify">Verify an existing card <ScanLine size={16} /></a>
        </div>
        <div className="mission-grid">
          {missions.map((mission) => (
            <a key={mission.id} href={`/studio?persona=${mission.id}`} className="mission-card" data-tone={mission.tone}>
              <div className="mission-top">
                <span className="mission-tag">{mission.tag}</span>
                <ArrowUpRight size={16} />
              </div>
              <h3>{mission.title}</h3>
              <p>{mission.flow}</p>
              <span className="mission-cta">{mission.cta} <ArrowRight size={14} /></span>
            </a>
          ))}
        </div>
      </section>

      <section className="architecture-section" aria-labelledby="arch-heading">
        <div className="arch-head">
          <div>
            <p className="section-kicker">AGENTIC ARCHITECTURE</p>
            <h2 id="arch-heading">Deterministic core. Guardrail-verified AI copilot.</h2>
          </div>
          <span className="arch-pill"><Sparkles size={13} /> LLM never awards skills</span>
        </div>
        <ol className="pipeline-rail">
          {pipeline.map((node) => (
            <li key={node.code}>
              <span className="node-code">{node.code}</span>
              <b>{node.name}</b>
              <small>{node.detail}</small>
            </li>
          ))}
        </ol>
        <div className="copilot-lane">
          <span className="lane-label"><Sparkles size={13} /> SIDECAR AI LAYER</span>
          <p><strong>Redaction wall</strong> (strips PII, IDs &amp; raw files) → <strong>Optional AI model</strong> (briefs, EN/MR/HI &amp; judge Q&amp;A) → <strong>Deterministic guardrail</strong> (blocks overreach &amp; falls back safely)</p>
        </div>
      </section>

      <section className="usp-section" aria-labelledby="usp-heading">
        <div className="landing-section-heading">
          <div>
            <p className="section-kicker">WHY THIS BEATS GENERIC WRAPPERS</p>
            <h2 id="usp-heading">Four architectural differentiators</h2>
          </div>
        </div>
        <div className="usp-grid">
          {usps.map(({ icon: Icon, kicker, title, body }) => (
            <article key={title} className="usp-card">
              <div className="usp-head"><span className="panel-icon"><Icon size={17} /></span><small>{kicker}</small></div>
              <h3>{title}</h3>
              <p>{body}</p>
            </article>
          ))}
        </div>
      </section>

      <Footer />
    </main>
  </>
}
