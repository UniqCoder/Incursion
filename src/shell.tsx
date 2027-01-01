import { Aperture, ArrowUpRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, type LlmStatus } from './api'

export function useAgentStatus() {
  const [status, setStatus] = useState<LlmStatus | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    api<LlmStatus>('/agent/status', undefined, controller.signal).then(setStatus).catch(() => {})
    return () => controller.abort()
  }, [])
  return status
}

export function Header({ studio = false }: { studio?: boolean }) {
  const agentStatus = useAgentStatus()
  const isLive = Boolean(agentStatus?.configured)
  const label = isLive ? `${agentStatus!.provider.toUpperCase()} LIVE` : 'LOCAL POLICY'
  return <header className="topbar">
    <div className="top-inner">
      <a href="/" className="brand"><span className="brand-icon"><Aperture size={20} /></span>saakshi<span>.</span></a>
      <nav aria-label="Main">
        <a href="/studio" aria-current={studio ? 'page' : undefined}>Agent Console</a>
        <a href="/verify" aria-current={location.pathname.startsWith('/verify') ? 'page' : undefined}>Verify <ArrowUpRight size={13} /></a>
        <a href="/metrics" aria-current={location.pathname === '/metrics' ? 'page' : undefined}>Benchmarks</a>
      </nav>
      <span className={isLive ? 'mode mode-live' : 'mode'} title={agentStatus ? `${agentStatus.provider}: ${agentStatus.model}` : 'Checking agent engine'}>
        <i className="pulse-dot" aria-hidden="true" />
        <span>{label}</span>
      </span>
    </div>
  </header>
}

export function Footer() {
  return null
}
