import { useEffect, useRef, useState } from 'react'
import { chatStream, health, isStatic } from './api'
import type { Scenario } from './types'
import { SEV_HE, STATUS_HE } from './util'

const SUGGEST = [
  'מה קרה ב-10:41?',
  'למה קפצה התראה על מכבש 3?',
  'אילו פקודות לא קיבלו read-back?',
  'אילו היתרי עבודה היו פעילים על מכבש 3?',
  'Summarize the shift for the EHS manager',
]

type Msg = { role: 'user' | 'assistant'; content: string; source?: string }

function staticAnswer(sc: Scenario, q: string) {
  const lines = [`${sc.alerts.length} התראות במשמרת:`]
  for (const a of sc.alerts) lines.push(`- ${a.id} · ${a.clock} · ${SEV_HE[a.severity]} · ${a.title_he} · ${STATUS_HE[a.status]}`)
  if (/היתר|permit|ptw/i.test(q))
    for (const p of sc.permits)
      lines.push(`- ${p.id} · ${p.equipment.join(', ')} · ${p.work} · ${p.status_history.map((h) => `${h.status} ${h.at}`).join(', ')}`)
  lines.push('\n(גרסה סטטית: הצ׳אט עם המודל המקומי רץ כשמפעילים את השרת)')
  return lines.join('\n')
}

export default function Ask({ sc, t }: { sc: Scenario; t: number }) {
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [upToNow, setUpToNow] = useState(false)
  const [llm, setLlm] = useState<{ llm: boolean; model: string } | null>(null)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    health().then(setLlm)
  }, [])
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [msgs])

  async function send(text: string) {
    if (!text.trim() || busy) return
    const history: Msg[] = [...msgs, { role: 'user', content: text }]
    setMsgs([...history, { role: 'assistant', content: '' }])
    setQ('')
    setBusy(true)
    try {
      if (isStatic()) {
        setMsgs([...history, { role: 'assistant', content: staticAnswer(sc, text), source: 'data' }])
      } else {
        let acc = ''
        const source = await chatStream(
          history.map(({ role, content }) => ({ role, content })),
          upToNow ? t : null,
          (chunk) => {
            acc += chunk
            setMsgs([...history, { role: 'assistant', content: acc }])
          },
        )
        setMsgs([...history, { role: 'assistant', content: acc, source }])
      }
    } catch (e) {
      setMsgs([...history, { role: 'assistant', content: `שגיאה: ${String(e)}` }])
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel ask">
      <div className="panel-h">
        <h2>שאל את המשמרת</h2>
        <span className="dim small">
          {llm?.llm ? `מודל מקומי · ${llm.model}` : isStatic() ? 'גרסה סטטית' : 'מודל מקומי לא זמין · מענה ישיר מהנתונים'}
        </span>
      </div>
      <div className="chat">
        {msgs.length === 0 && (
          <div className="intro">
            <p>שאלות חופשיות על המשמרת. התשובות מבוססות רק על התמלול, אירועי המצלמה, היתרי העבודה והנהלים, ומחושבות על השרת המקומי.</p>
            <div className="suggest">
              {SUGGEST.map((s) => (
                <button key={s} onClick={() => send(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            <div className="bubble" dir="auto">
              {m.content || (busy && i === msgs.length - 1 ? '…' : '')}
            </div>
            {m.source && <div className="src mono">{m.source.startsWith('llm') ? m.source.replace('llm:', 'LLM · ') : 'מהנתונים'}</div>}
          </div>
        ))}
        <div ref={endRef} />
      </div>
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault()
          send(q)
        }}
      >
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="שאל על המשמרת…" dir="auto" />
        <label className="small dim">
          <input type="checkbox" checked={upToNow} onChange={(e) => setUpToNow(e.target.checked)} /> רק עד נקודת השידור
        </label>
        <button type="submit" disabled={busy || !q.trim()}>
          שלח
        </button>
      </form>
    </section>
  )
}
