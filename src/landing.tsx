import { ArrowDown, ArrowRight, ArrowUpRight, BadgeCheck, Braces, Fingerprint, GitBranch, LockKeyhole, ScanLine } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { useReducedMotion } from 'motion/react'
import { Footer, Header } from './shell'

const EvidenceScene = lazy(() => import('./EvidenceScene'))

const flow = [
  { title: 'Check the work', description: 'The agent compares the activity trail with the local runner’s actual outputs.', icon: GitBranch },
  { title: 'Test the skill', description: 'Fix a workflow in a sandbox and run your repair against four hidden cases.', icon: Braces },
  { title: 'Share the proof', description: 'Send a verifiable card with the tested result. You control who sees your identity.', icon: ScanLine },
]

export function Landing() {
  const reducedMotion = useReducedMotion()
  return <>
    <Header />
    <main className="workspace landing">
      <section className="landing-hero" aria-labelledby="landing-headline">
        <div className="landing-copy">
          <p className="eyebrow"><span /> SAAKSHI / PROOF OF WORK</p>
          <h1 id="landing-headline">Prove the skill<br className="headline-break" /> behind <em>the work.</em></h1>
          <p className="landing-summary">Saakshi checks a work session, asks you to repair the workflow, and turns your tested result into a skill card anyone can verify.</p>
          <div className="landing-actions">
            <a className="primary" href="/studio">Try the live demo <ArrowUpRight size={19} /></a>
            <a className="landing-secondary" href="/metrics">See evaluation <ArrowRight size={17} /></a>
          </div>
          <p className="landing-data"><LockKeyhole size={15} /> Synthetic sessions · real local execution</p>
        </div>

        <div className="proof-art">
          <div className="art-caption"><Fingerprint size={18} /> WORKFLOW → EVIDENCE → CARD</div>
          <Suspense fallback={null}><EvidenceScene stage={3} reducedMotion={Boolean(reducedMotion)} /></Suspense>
          <div className="sample-card" aria-label="Example skill card">
            <div className="sample-top"><span><BadgeCheck size={18} /> Skill record</span><small>EXAMPLE</small></div>
            <h2>CSV workflow<br />repair</h2>
            <div className="sample-bottom"><div><strong>4/4</strong><span>Hidden cases passed</span></div><span className="sample-private"><LockKeyhole size={14} /> Identity hidden</span></div>
          </div>
        </div>
      </section>

      <section className="landing-flow" aria-labelledby="landing-flow-title">
        <div className="landing-section-heading"><h2 id="landing-flow-title">From work to proof</h2><ArrowDown size={24} aria-hidden="true" /></div>
        <ol>
          {flow.map(({ title, description, icon: Icon }, index) => <li key={title}>
            <div className="flow-mark"><Icon size={19} /><span>{String(index + 1).padStart(2, '0')}</span></div>
            <h3>{title}</h3><p>{description}</p>
          </li>)}
        </ol>
      </section>

      <section className="scenario-strip" aria-labelledby="scenario-heading">
        <div><h2 id="scenario-heading">What happens when the evidence is weak?</h2>
          <p>Try the two sessions the agent routes to a reviewer.</p></div>
        <div className="scenario-links">
          <a href="/studio?persona=padded">Padded profile <ArrowUpRight size={17} /></a>
          <a href="/studio?persona=scripted">Scripted activity <ArrowUpRight size={17} /></a>
        </div>
      </section>
      <Footer />
    </main>
  </>
}
