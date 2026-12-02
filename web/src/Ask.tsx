import { useEffect, useRef, useState } from 'react'
import { chatStream, health, isStatic } from './api'
import type { Scenario } from './types'
import { SEV_HE, STATUS_HE } from './util'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'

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
    <Card className="mx-auto w-full max-w-4xl gap-0 py-0">
      <CardHeader className="flex items-center gap-2 border-b border-border px-4 py-3">
        <CardTitle className="text-base">שאל את המשמרת</CardTitle>
        <Badge variant="outline" className="ms-auto text-muted-foreground">
          {llm?.llm ? `מודל מקומי · ${llm.model}` : isStatic() ? 'גרסה סטטית' : 'מענה ישיר מהנתונים'}
        </Badge>
      </CardHeader>
      <CardContent className="flex max-h-[62vh] min-h-[420px] flex-col gap-3 overflow-y-auto px-4 py-4">
        {msgs.length === 0 && (
          <div className="flex flex-col gap-3">
            <p className="m-0 text-sm text-muted-foreground">התשובות מבוססות רק על נתוני המשמרת, ומחושבות על השרת המקומי.</p>
            <div className="flex flex-wrap gap-2">
              {SUGGEST.map((x) => (
                <Button key={x} variant="outline" size="sm" className="rounded-full" onClick={() => send(x)}>
                  {x}
                </Button>
              ))}
            </div>
          </div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={cn('flex max-w-[85%] flex-col', m.role === 'user' ? 'self-start' : 'self-end')}>
            <div
              dir="auto"
              className={cn(
                'rounded-xl px-3.5 py-2.5 text-[15px] leading-relaxed whitespace-pre-wrap',
                m.role === 'user' ? 'bg-secondary' : 'bg-muted/40 ring-1 ring-border',
              )}
            >
              {m.content || (busy && i === msgs.length - 1 ? '…' : '')}
            </div>
            {m.source && (
              <div className="mono mt-1 text-[10px] text-muted-foreground">
                {m.source.startsWith('llm') ? m.source.replace('llm:', 'LLM · ') : 'מהנתונים'}
              </div>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </CardContent>
      <form
        className="flex flex-wrap items-center gap-2 border-t border-border px-4 py-3"
        onSubmit={(e) => {
          e.preventDefault()
          send(q)
        }}
      >
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="שאל על המשמרת…" dir="auto" className="min-w-52 flex-1" />
        <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <input type="checkbox" checked={upToNow} onChange={(e) => setUpToNow(e.target.checked)} /> רק עד נקודת השידור
        </label>
        <Button type="submit" disabled={busy || !q.trim()}>
          שלח
        </Button>
      </form>
    </Card>
  )
}
