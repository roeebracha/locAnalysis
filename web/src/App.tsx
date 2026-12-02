import { useCallback, useEffect, useRef, useState } from 'react'
import Ask from './Ask'
import Bidi from './Bidi'
import { loadScenario } from './api'
import Cockpit from './Cockpit'
import Procedures from './Procedures'
import ReportView from './ReportView'
import type { Scenario } from './types'
import { clockAt } from './util'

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

export default function App() {
  const [sc, setSc] = useState<Scenario | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('cockpit')
  const [t, setT] = useState(0)
  const [toast, setToast] = useState<string | null>(null)
  const [freshId, setFreshId] = useState<string | null>(null)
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

  // new alert while playing forward -> toast + sound
  const prevT = useRef(0)
  useEffect(() => {
    if (!sc) return
    const fired = sc.alerts.filter((a) => a.fire_reel_t > prevT.current && a.fire_reel_t <= t && t - prevT.current < 1.5)
    prevT.current = t
    if (fired.length) {
      const a = fired[fired.length - 1]
      setToast(`התראה חדשה · ${a.id} · ${a.clock} · ${a.title_he}`)
      setFreshId(a.id)
      if (sound) beep()
      const h = setTimeout(() => setToast(null), 5000)
      const h2 = setTimeout(() => setFreshId(null), 8000)
      return () => {
        clearTimeout(h)
        clearTimeout(h2)
      }
    }
  }, [t, sc, sound])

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

  if (err) return <div className="boot">לא נמצאו נתוני תרחיש: {err}. הרץ את ה-pipeline (make demo).</div>
  if (!sc) return <div className="boot">טוען…</div>

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">
            <rect x="1" y="1" width="34" height="34" rx="9" fill="#132235" stroke="#2C5A8A" />
            <circle cx="18" cy="23" r="3" fill="#5AA9FF" />
            <path d="M11.5 17.5a9 9 0 0 1 13 0M7.5 13.5a14.5 14.5 0 0 1 21 0" fill="none" stroke="#5AA9FF" strokeWidth="2" strokeLinecap="round" />
          </svg>
          <div>
            <div className="name">LocAnalysis</div>
            <div className="sub">ניטור קשר, מצלמות ונהלים · חדר בקרה</div>
          </div>
        </div>
        <nav aria-label="מסכים">
          <button aria-current={tab === 'cockpit'} onClick={() => setTab('cockpit')}>
            קוקפיט
          </button>
          <button aria-current={tab === 'procedures'} onClick={() => setTab('procedures')}>
            נהלים והיתרים
          </button>
          <button aria-current={tab === 'report'} onClick={() => setTab('report')}>
            דוח בטיחות
          </button>
          <button aria-current={tab === 'ask'} onClick={() => setTab('ask')}>
            שאל את המשמרת
          </button>
        </nav>
        <div className="status-row">
          <span className="dim small">{sc.site}</span>
          <span className="replay">
            <i />
            שידור חוזר · נתוני הדגמה
          </span>
          <button className="icon" onClick={() => setSound(!sound)} title="צליל התראה" aria-pressed={sound}>
            {sound ? '🔔' : '🔕'}
          </button>
          <span className="mono clock">{clockAt(sc, t)}</span>
        </div>
      </header>

      {toast && (
        <div className="toast" role="alert">
          <Bidi text={toast} />
        </div>
      )}

      <main>
        <div style={{ display: tab === 'cockpit' ? 'block' : 'none' }}>
          <Cockpit sc={sc} t={t} videoRef={videoRef} onSeek={seek} freshId={freshId} />
        </div>
        {tab === 'procedures' && <Procedures sc={sc} onSeek={seek} />}
        {tab === 'report' && <ReportView onSeek={seek} />}
        {tab === 'ask' && <Ask sc={sc} t={t} />}
      </main>

      <footer>
        <span>
          וידאו אמיתי ממצלמת אבטחה (מערך נתונים פתוח). הקשר, ההיתרים והבידודים שוחזרו להמחשה. האלגוריתמים (זיהוי ומעקב בווידאו, תמלול קשר, מנוע הכללים) רצים על
          הנתונים האלה בפועל.
        </span>
        <span className="mono" dir="ltr">
          ASR: {sc.asr.engine}
          {sc.asr.model ? ` ${sc.asr.model}` : ''} · Vision: {sc.vision.detector} + {sc.vision.tracker} · generated {sc.generated_at}
        </span>
        <span className="dim" dir="ltr">
          {sc.credit}
        </span>
      </footer>
    </div>
  )
}
