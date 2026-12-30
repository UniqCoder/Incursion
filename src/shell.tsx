import { Aperture, ArrowUpRight, FlaskConical, ShieldCheck } from 'lucide-react'

export function Header({ studio = false }: { studio?: boolean }) {
  return <header className="topbar">
    <div className="top-inner">
      <a href="/" className="brand"><span className="brand-icon"><Aperture size={20} /></span>saakshi<span>.</span></a>
      <nav aria-label="Main">
        <a href="/studio" aria-current={studio ? 'page' : undefined}>Studio</a>
        <a href="/verify" aria-current={location.pathname.startsWith('/verify') ? 'page' : undefined}>Verify <ArrowUpRight size={13} /></a>
        <a href="/metrics" aria-current={location.pathname === '/metrics' ? 'page' : undefined}>Metrics</a>
      </nav>
      <span className="mode"><FlaskConical size={14} aria-hidden="true" /><span>Synthetic demo</span></span>
    </div>
  </header>
}

export function Footer() {
  return <footer className="foot"><span>INCURSION / RP-4</span><span><ShieldCheck size={15} /> Privacy-first skill records</span></footer>
}
