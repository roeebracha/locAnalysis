import { Cctv, Check, ChevronDown, ClipboardList, Play, Radio, X } from 'lucide-react'
import { media } from './api'
import Bidi from './Bidi'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { SEV_HE, SEV_VAR, SOURCE_HE, STATUS_HE, alertClaim, alertObserved, alertSource } from '@/lib/scenario'
import type { Alert, Scenario } from './types'
import { ruleLabel } from './util'

export function statusAt(a: Alert, t: number): Alert['status'] {
  if (a.status === 'resolved' && a.resolved_reel_t != null && a.resolved_reel_t <= t) return 'resolved'
  if (a.status === 'handled' && a.updates.length && a.updates[0].reel_t <= t) return 'handled'
  return 'open'
}

const SOURCE_ICON = { camera: Cctv, register: ClipboardList, radio: Radio }

/** Radio said X, the other source shows Y. The core of every alert, in two lines. */
export function Contradiction({ a, sc, onSeek }: { a: Alert; sc: Scenario; onSeek?: (t: number) => void }) {
  const claim = alertClaim(a)
  const src = alertSource(a)
  const Icon = SOURCE_ICON[src]
  return (
    <div className="flex min-w-0 flex-col gap-1 text-[13px]">
      {claim && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation()
            onSeek?.(claim.reel_t - 0.2)
          }}
          className="flex w-full min-w-0 items-center gap-2 rounded-md bg-[var(--radio-bg)] px-2 py-1 text-start hover:ring-1 hover:ring-[var(--radio)]"
        >
          <Radio className="size-3.5 shrink-0 text-[var(--radio)]" />
          <span className="shrink-0 text-muted-foreground">{claim.speaker}</span>
          <span dir="ltr" className="min-w-0 truncate text-foreground">
            “{claim.quote}”
          </span>
        </button>
      )}
      <div className="flex w-full min-w-0 items-center gap-2 rounded-md px-2 py-1" style={{ background: 'color-mix(in oklch, var(--sev-critical) 14%, transparent)' }}>
        <Icon className="size-3.5 shrink-0" style={{ color: 'var(--sev-critical)' }} />
        <span className="shrink-0 text-muted-foreground">{SOURCE_HE[src]}</span>
        <span className="font-medium">{alertObserved(a, sc)}</span>
      </div>
    </div>
  )
}

export default function AlertCard({
  a,
  sc,
  t,
  fresh,
  expanded,
  onToggle,
  onSeek,
}: {
  a: Alert
  sc: Scenario
  t: number
  fresh: boolean
  expanded: boolean
  onToggle: () => void
  onSeek: (t: number) => void
}) {
  const st = statusAt(a, t)
  const done = st !== 'open'
  const updates = a.updates.filter((u) => u.reel_t <= t)
  return (
    <article
      className={cn(
        'min-w-0 overflow-hidden rounded-lg border border-border bg-card/60 transition-colors',
        fresh && 'animate-[alert-flash_1.2s_ease-in-out_3]',
        done && 'opacity-70',
      )}
      style={{ borderInlineStartWidth: 4, borderInlineStartColor: SEV_VAR[a.severity] }}
    >
      <div
        role="button"
        tabIndex={0}
        onClick={onToggle}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            onToggle()
          }
        }}
        className="flex w-full cursor-pointer flex-col gap-2 p-3 text-start"
        aria-expanded={expanded}
      >
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold" style={{ color: SEV_VAR[a.severity] }}>
            {SEV_HE[a.severity]}
          </span>
          <span className="mono text-xs text-muted-foreground">{a.clock}</span>
          <Badge variant={done ? 'outline' : 'destructive'} className={cn('ms-auto', done && 'text-[var(--ok)]')}>
            {done ? <Check /> : null}
            {STATUS_HE[st]}
          </Badge>
          <ChevronDown className={cn('size-4 text-muted-foreground transition-transform', expanded && 'rotate-180')} />
        </div>
        <h3 className="text-[15px] leading-snug font-semibold">
          <Bidi text={a.title_he} />
        </h3>
        <Contradiction a={a} sc={sc} onSeek={onSeek} />
      </div>

      {expanded && (
        <div className="flex flex-col gap-3 border-t border-border px-3 pt-2 pb-3">
          <ul className="flex flex-col gap-1 text-[13px] leading-relaxed">
            {a.checks.map((c, i) => (
              <li key={i} className="flex gap-2">
                <span className="w-4 shrink-0 text-center font-bold" style={{ color: c.ok === false ? 'var(--sev-critical)' : c.ok ? 'var(--ok)' : undefined }}>
                  {c.ok === false ? <X className="inline size-3.5" /> : c.ok ? <Check className="inline size-3.5" /> : '·'}
                </span>
                <span className={c.ok == null ? 'text-muted-foreground' : undefined}>
                  <Bidi text={c.text_he} />
                </span>
              </li>
            ))}
          </ul>
          {updates.length > 0 && (
            <ul className="flex flex-col gap-1 rounded-md bg-[color-mix(in_oklch,var(--ok)_12%,transparent)] px-2 py-1.5 text-[13px]">
              {updates.map((u, i) => (
                <li key={i}>
                  <span className="mono text-muted-foreground">{u.clock}</span> <Bidi text={u.text_he} />
                </li>
              ))}
            </ul>
          )}
          <div className="flex flex-wrap gap-1.5">
            {a.rules.map((r) => (
              <Badge key={r} variant="outline" className={r.startsWith('LSR') ? 'text-[var(--sev-medium)]' : 'text-muted-foreground'}>
                {ruleLabel(sc, r)}
              </Badge>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {a.evidence.vision.map((v, i) => (
              <button key={`v${i}`} type="button" onClick={() => onSeek(v.reel_t0)} className="group relative overflow-hidden rounded-md ring-1 ring-border" title="הצג את קטע הווידאו">
                {v.thumb && <img src={media(v.thumb)} alt="" className="block w-36" />}
                <span className="absolute inset-0 grid place-items-center bg-black/40 opacity-80 group-hover:opacity-100">
                  <Play className="size-5 fill-white text-white" />
                </span>
              </button>
            ))}
            {a.evidence.radio.map((r) => (
              <Button key={r.tx} variant="outline" size="xs" onClick={() => onSeek(r.reel_t - 0.2)} title={r.quote}>
                <Radio /> <span className="mono">{r.clock}</span> {r.speaker}
              </Button>
            ))}
            {a.evidence.permits.map((p) => (
              <Badge key={p.id} variant="outline" title={p.work}>
                <ClipboardList /> {p.id} · {p.status}
              </Badge>
            ))}
          </div>
        </div>
      )}
    </article>
  )
}
