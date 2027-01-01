import { ArrowRight, BadgeCheck, CircleAlert, Fingerprint, LockKeyhole, RefreshCw, ScanLine, ShieldCheck } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { ZodError } from 'zod'
import { Footer, Header } from './shell'
import { verifyCard, type VerifiedCard } from './verify'

const language = {
  en: {
    active: 'Verified and active', revoked: 'Card revoked', expired: 'Card expired', unavailable: 'Live status unavailable',
    title: 'Skill record', tested: 'Challenge-tested', claim: 'CSV workflow repair', passed: 'hidden cases passed',
    proven: 'Proven', receipt: 'Card signature and demo witness receipt validated.',
    observed: 'Observed', activity: 'Workflow error and input mapping repair.',
    inferred: 'Inferred', cleaning: 'Data cleaning was suggested by the evidence.',
    limits: 'Not proven', unknown: 'Identity, original authorship, source authenticity or whether outside help was used.',
    source: 'Synthetic workflow evidence · Local demo witness', ledger: 'Claim ledger', witnessed: 'Demo timestamp',
    practice: 'The repair restored the input mapping and handled invalid CSV rows.',
    flagged: 'Execution evidence flagged', reviewed: 'Session reviewed', insufficient: 'Insufficient evidence to award a skill claim.',
    reviewedPass: 'The reviewer excluded the idle interval from the skill assessment and allowed the repair test.',
    judge: 'Signed judge receipt validated',
    runner: 'Signed local execution receipt validated',
  },
  mr: {
    active: 'पडताळलेले आणि सक्रिय', revoked: 'कार्ड रद्द केले आहे', expired: 'कार्डची मुदत संपली', unavailable: 'सद्यस्थिती उपलब्ध नाही',
    title: 'कौशल्य नोंद', tested: 'चाचणीद्वारे तपासलेले', claim: 'CSV कार्यप्रवाह दुरुस्ती', passed: 'गुप्त चाचण्या उत्तीर्ण',
    proven: 'सिद्ध', receipt: 'कार्डची स्वाक्षरी आणि प्रात्यक्षिक साक्षीची पावती पडताळली.',
    observed: 'निरीक्षण', activity: 'कार्यप्रवाहातील त्रुटी आणि इनपुट मॅपिंगची दुरुस्ती.',
    inferred: 'अनुमान', cleaning: 'पुराव्यावरून डेटा स्वच्छतेचे कौशल्य सूचित होते.',
    limits: 'सिद्ध झालेले नाही', unknown: 'ओळख, मूळ लेखकत्व, स्रोताची सत्यता किंवा बाहेरील मदतीचा वापर.',
    source: 'कृत्रिम कार्यप्रवाह पुरावा · स्थानिक प्रात्यक्षिक साक्षीदार', ledger: 'दाव्यांची नोंद', witnessed: 'प्रात्यक्षिक वेळ',
    practice: 'दुरुस्तीत इनपुट मॅपिंग पूर्ववत केले आणि अवैध CSV ओळी हाताळल्या.',
    flagged: 'कार्याच्या पुराव्यात विसंगती आढळली', reviewed: 'सत्राचे पुनरावलोकन झाले', insufficient: 'कौशल्याचा दावा मंजूर करण्यासाठी अपुरा पुरावा.',
    reviewedPass: 'परीक्षकाने निष्क्रिय वेळ वगळला आणि दुरुस्ती चाचणीला परवानगी दिली.',
    judge: 'परीक्षणाची स्वाक्षरी केलेली पावती पडताळली',
    runner: 'स्थानिक कार्यवाहीची स्वाक्षरी केलेली पावती पडताळली',
  },
  hi: {
    active: 'सत्यापित और सक्रिय', revoked: 'कार्ड रद्द कर दिया गया', expired: 'कार्ड की अवधि समाप्त', unavailable: 'वर्तमान स्थिति उपलब्ध नहीं है',
    title: 'कौशल रिकॉर्ड', tested: 'चुनौती में परखा गया', claim: 'CSV वर्कफ़्लो की मरम्मत', passed: 'गुप्त परीक्षण सफल',
    proven: 'प्रमाणित', receipt: 'कार्ड के हस्ताक्षर और डेमो गवाह की रसीद सत्यापित हैं।',
    observed: 'देखा गया', activity: 'वर्कफ़्लो त्रुटि और इनपुट मैपिंग की मरम्मत।',
    inferred: 'अनुमानित', cleaning: 'साक्ष्य डेटा सफ़ाई के कौशल का संकेत देता है।',
    limits: 'प्रमाणित नहीं', unknown: 'पहचान, मूल रचनाकार, स्रोत की प्रामाणिकता या बाहरी सहायता का उपयोग।',
    source: 'सिंथेटिक वर्कफ़्लो साक्ष्य · स्थानीय डेमो गवाह', ledger: 'दावों का विवरण', witnessed: 'डेमो का समय',
    practice: 'मरम्मत ने इनपुट मैपिंग बहाल की और अमान्य CSV पंक्तियों को संभाला।',
    flagged: 'कार्य के साक्ष्य में विसंगति मिली', reviewed: 'सत्र की समीक्षा हुई', insufficient: 'कौशल दावा स्वीकार करने के लिए अपर्याप्त साक्ष्य।',
    reviewedPass: 'समीक्षक ने निष्क्रिय समय हटाया और मरम्मत की परीक्षा की अनुमति दी।',
    judge: 'परीक्षण की हस्ताक्षरित रसीद सत्यापित',
    runner: 'स्थानीय निष्पादन की हस्ताक्षरित रसीद सत्यापित',
  },
}

export function Verifier({ id }: { id?: string }) {
  const [languageCode, setLanguageCode] = useState<keyof typeof language>('en')
  const [result, setResult] = useState<VerifiedCard>()
  const [error, setError] = useState('')
  const [input, setInput] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [elapsed, setElapsed] = useState<number>()
  const edited = new URLSearchParams(location.search).get('demo') === 'edited'
  const l = language[languageCode]

  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    verifyCard(id, controller.signal, edited).then(setResult).catch((failure) => {
      if (!controller.signal.aborted) {
        setError(failure instanceof ZodError ? 'The card or trust metadata is malformed.' : failure.message)
      }
    })
    return () => controller.abort()
  }, [id, refresh, edited])

  function openLink(event: FormEvent) {
    event.preventDefault()
    try {
      const url = new URL(input.trim(), location.origin)
      if (url.origin !== location.origin || !/^\/verify\/[A-Za-z0-9_-]+\/?$/.test(url.pathname)) {
        throw new Error()
      }
      location.assign(url.pathname)
    } catch { setError('Enter a verification link from this Saakshi deployment.') }
  }

  return <>
    <Header />
    <main className="workspace verify-workspace">
      <div className="workspace-heading"><div><div className="breadcrumb"><span>DOSSIER VERIFIER</span></div><h1>Verify a dossier<span>.</span></h1></div>
        {id && <select aria-label="Card language" value={languageCode} onChange={(event) => setLanguageCode(event.target.value as keyof typeof language)}>
          <option value="en">English</option><option value="mr">मराठी</option><option value="hi">हिन्दी</option>
        </select>}
      </div>
      {!id && <section className="panel verify-entry">
        <span className="panel-icon"><ScanLine size={20} /></span>
        <h2>Open a skill record</h2><p>Paste a verification link from a candidate’s card.</p>
        <form onSubmit={openLink}><label>Verification link <input required value={input} onChange={(event) => setInput(event.target.value)} placeholder="/verify/…" /></label>
          <button className="primary">Verify card <ArrowRight size={16} /></button>
        </form>
        {error && <p role="alert" className="fault">{error}</p>}
      </section>}
      {id && !result && <section className="panel verify-entry">
        {error ? <><h2>Verification failed</h2>{edited && <p>This demo edited the candidate field in a copy of the signed card.</p>}<p role="alert" className="fault">{error}</p></> : <p role="status">Checking signatures and live status…</p>}
      </section>}
      {result && <div className="verify-layout" lang={languageCode}>
        <section className="credential">
          <div className="credential-top"><Fingerprint size={24} /><span>{l.title}</span></div>
          <h2>{result.card.subject}</h2><span className="credential-source">{l.source}</span>
          {result.card.tested ? <div className="credential-claim"><small>{l.tested}</small><h3>{l.claim}</h3><p>{l.practice}</p>
            <strong>{result.card.tested.passed}/{result.card.tested.total}</strong> {l.passed}
          </div> : <div className="credential-claim"><h3>{result.card.assessment === 'flagged' ? l.flagged : l.reviewed}</h3><p>{l.insufficient}</p></div>}
          <div className="credential-bottom"><LockKeyhole size={15} /> <span>{result.card.id}</span></div>
        </section>
        <section className="panel ledger">
          <div className={'status ' + result.status} role="status">
            {result.status === 'active' ? <BadgeCheck size={20} /> : <CircleAlert size={20} />} {l[result.status]}
            <button aria-label="Refresh verification" className="refresh" onClick={() => { setError(''); setResult(undefined); setRefresh(refresh + 1) }}><RefreshCw size={17} /></button>
          </div>
          <h2>{l.ledger}</h2>
          <dl>
            <div><dt><ShieldCheck size={16} /> {l.proven}</dt><dd>{l.receipt}</dd>
              {result.runner && <dd>{l.runner} · {result.runner.succeeded}/{result.runner.attempted}</dd>}</div>
            {result.card.tested && <div><dt>{l.tested}</dt><dd>{l.claim} · {result.card.tested.passed}/{result.card.tested.total}</dd>
              {result.judgeSuite && <dd>{l.judge} · <code>{result.judgeSuite}</code></dd>}</div>}
            {!!result.card.observed.length && <div><dt>{l.observed}</dt><dd>{l.activity}</dd></div>}
            {!!result.card.inferred.length && <div><dt>{l.inferred}</dt><dd>{l.cleaning}</dd></div>}
            {result.card.assessment !== 'clear' && <div><dt>{result.card.assessment === 'flagged' ? l.flagged : l.reviewed}</dt><dd>{result.card.review === 'continue' ? l.reviewedPass : l.insufficient}</dd></div>}
            <div><dt>{l.limits}</dt><dd>{l.unknown}</dd></div>
          </dl>
          <small className="muted">{l.witnessed} · <time dateTime={result.witnessedAt}>{new Date(result.witnessedAt).toLocaleString(languageCode)}</time></small>
        </section>
      </div>}
      {result?.status === 'active' && <section className="panel timed-check">
        <p>For a timed reviewer check, identify the result and one limit of this record, then finish the check.</p>
        <div className="action-row">
          <button className="secondary" disabled={elapsed !== undefined} onClick={() => setElapsed(performance.now() / 1000)}>Finish timed check</button>
          {id && !edited && <a className="text-button" href={'/verify/' + id + '?demo=edited'}>Compare tampered copy</a>}
        </div>
        {elapsed !== undefined && <p role="status"><strong>{elapsed.toFixed(1)} seconds</strong> · {elapsed < 60 ? 'Within the 60-second target' : 'Over the 60-second target'}</p>}
      </section>}
      <Footer />
    </main>
  </>
}
