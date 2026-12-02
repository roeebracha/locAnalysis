import { Bell, BellOff } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { statusAt } from './AlertCard'
import Ask from './Ask'
import { loadScenario } from './api'
import Cockpit from './Cockpit'
import Procedures from './Procedures'
import ReportView from './ReportView'
import type { Scenario } from './types'
import { clockAt } from './util'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'

type Tab = 'cockpit' | 'procedures' | 'report' | 'ask'

function beep() {
  try {
    const ctx = new AudioContext()
    const o = ctx.createOscillator()
    const g = ctx.createGain()
    o.frequency.value = 880
    g.gain.setValueAtTime(0.0001, ctx.currentTime)
    g.gain.exponentialRampToValueAtTime(0.15, ctx.currentTime + 0.02)
    g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.35)
    o.connect(g).connect(ctx.destination)
    o.start()
    o.stop(ctx.currentTime + 0.4)
  } catch {
    /* audio not allowed */
  }
}

function Logo() {
  return (
    <svg width="32" height="32" viewBox="0 0 36 36" aria-hidden="true">
      <rect x="1" y="1" width="34" height="34" rx="9" fill="oklch(0.25 0.04 250)" stroke="oklch(0.5 0.1 250)" />
      <circle cx="18" cy="23" r="3" fill="var(--radio)" />
      <path d="M11.5 17.5a9 9 0 0 1 13 0M7.5 13.5a14.5 14.5 0 0 1 21 0" fill="none" stroke="var(--radio)" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

export default function App() {
  const [sc, setSc] = useState<Scenario | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('cockpit')
  const [t, setT] = useState(0)
  const [freshId, setFreshId] = useState<string | null>(null)
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [sound, setSound] = useState(true)
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const lastT = useRef(0)

  useEffect(() => {
    loadScenario().then(setSc).catch((e) => setErr(String(e)))
  }, [])

  // follow the video clock
  useEffect(() => {
    let raf = 0
    const tick = () => {
      const v = videoRef.current
      if (v) {
        const now = v.currentTime
        if (Math.abs(now - lastT.current) > 0.05) {
          lastT.current = now
          setT(now)
        }
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [sc, tab])

  // a new alert while playing forward -> banner on the video + sound (cards stay collapsed: less text)
  const prevT = useRef(0)
  useEffect(() => {
    if (!sc) return
    const fired = sc.alerts.filter((a) => a.fire_reel_t > prevT.current && a.fire_reel_t <= t && t - prevT.current < 1.5)
    prevT.current = t
    if (fired.length) {
      const a = fired[fired.length - 1]
      setFreshId(a.id)
      if (sound) beep()
    }
  }, [t, sc, sound])

  // the banner closes by itself; its timer must not restart on every video frame
  useEffect(() => {
    if (!freshId) return
    const h = setTimeout(() => setFreshId(null), 6000)
    return () => clearTimeout(h)
  }, [freshId])

  const seek = useCallback((s: number) => {
    setTab('cockpit')
    setTimeout(() => {
      const v = videoRef.current
      if (v) {
        v.currentTime = Math.max(0, s)
        v.play().catch(() => {})
      }
    }, 50)
  }, [])

  if (err) return <div className="p-16 text-center text-muted-foreground">לא נמצאו נתוני תרחיש: {err}. הרץ את ה-pipeline (make demo).</div>
  if (!sc) return <div className="p-16 text-center text-muted-foreground">טוען…</div>

  const open = sc.alerts.filter((a) => a.fire_reel_t <= t && statusAt(a, t) === 'open').length

  return (
    <div className="mx-auto flex max-w-[1680px] flex-col gap-4 px-5 py-4">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <div className="flex items-center gap-2.5">
          <Logo />
          <span className="text-lg font-bold">LocAnalysis</span>
        </div>
        <Tabs value={tab} onValueChange={(v) => setTab(v as Tab)}>
          <TabsList className="h-9!">
            <TabsTrigger value="cockpit" className="px-3">
              קוקפיט
              {open > 0 && (
                <Badge variant="destructive" className="h-4 min-w-4 px-1 text-[10px]">
                  {open}
                </Badge>
              )}
            </TabsTrigger>
            <TabsTrigger value="procedures" className="px-3">
              נהלים והיתרים
            </TabsTrigger>
            <TabsTrigger value="report" className="px-3">
              דוח
            </TabsTrigger>
            <TabsTrigger value="ask" className="px-3">
              שאל
            </TabsTrigger>
          </TabsList>
        </Tabs>
        <div className="ms-auto flex items-center gap-3">
          <Badge variant="outline" className="text-[var(--sev-medium)]" title="וידאו אמיתי; קשר, היתרים ובידודים שוחזרו להמחשה">
            הדגמה
          </Badge>
          <Button variant="ghost" size="icon-sm" onClick={() => setSound(!sound)} title="צליל התראה" aria-pressed={sound}>
            {sound ? <Bell /> : <BellOff />}
          </Button>
          <span className="mono text-2xl font-semibold tabular-nums">{clockAt(sc, t)}</span>
        </div>
      </header>

      <main>
        <div style={{ display: tab === 'cockpit' ? 'block' : 'none' }}>
          <Cockpit
            sc={sc}
            t={t}
            videoRef={videoRef}
            onSeek={seek}
            freshId={freshId}
            onDismissFresh={() => setFreshId(null)}
            expandedId={expandedId}
            onToggle={(id) => setExpandedId((cur) => (cur === id ? null : id))}
          />
        </div>
        {tab === 'procedures' && <Procedures sc={sc} onSeek={seek} />}
        {tab === 'report' && <ReportView onSeek={seek} />}
        {tab === 'ask' && <Ask sc={sc} t={t} />}
      </main>

      <p dir="ltr" className="text-center text-[11px] text-muted-foreground">
        ASR: {sc.asr.engine}
        {sc.asr.model ? ` ${sc.asr.model}` : ''} · Vision: {sc.vision.detector} + {sc.vision.tracker} · all processing on-prem
      </p>
    </div>
  )
}
