import { createRoot } from 'react-dom/client'
import { lazy, Suspense } from 'react'
import '@fontsource-variable/dm-sans'
import '@fontsource/fahkwang/latin-600.css'
import '@fontsource/fahkwang/latin-700.css'
import './styles.css'

const Studio = lazy(() => import('./studio').then((module) => ({ default: module.Studio })))
const Landing = lazy(() => import('./landing').then((module) => ({ default: module.Landing })))
const Verifier = lazy(() => import('./verifier').then((module) => ({ default: module.Verifier })))
const Reveal = lazy(() => import('./demo').then((module) => ({ default: module.Reveal })))
const DemoMetrics = lazy(() => import('./demo').then((module) => ({ default: module.DemoMetrics })))

const path = location.pathname.split('/').filter(Boolean)
const cardId = path[0] === 'verify' ? path[1] : undefined
const screen = path[0] === 'verify' ? <Verifier id={cardId} /> :
  path[0] === 'reveal' ? <Reveal id={path[1]} /> :
  path[0] === 'metrics' ? <DemoMetrics /> : path[0] === 'studio' ? <Studio /> : <Landing />
createRoot(document.getElementById('root')!).render(
  <Suspense fallback={<main className="workspace"><p role="status">Loading Saakshi…</p></main>}>
    {screen}
  </Suspense>,
)
