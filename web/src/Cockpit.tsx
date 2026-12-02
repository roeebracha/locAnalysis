import { AlertTriangle, Bell, Cctv, Check, Radio, Users, X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import AlertCard, { statusAt } from './AlertCard'
import { media } from './api'
import Bidi from './Bidi'
import Timeline from './Timeline'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import { SEV_VAR, SOURCE_HE, alertClaim, alertObserved, alertSource, glossHe, readbackOf } from '@/lib/scenario'
import type { Alert, Scenario } from './types'
import { incidentAt, segmentAt } from './util'

function Stat({ icon: Icon, value, label, tone }: { icon: typeof Bell; value: React.ReactNode; label: string; tone?: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-md bg-muted/60 px-2 py-1 text-xs text-muted-foreground">
      <Icon className="size-3.5" />
      <b className="mono text-sm font-semibold text-foreground" style={tone ? { color: tone } : undefined}>
        {value}
      </b>
      {label}
    </span>
  )
}

/** New alert, shown on the video itself: the moment radio and camera disagree. */
function AlertBanner({ a, sc, onClose }: { a: Alert; sc: Scenario; onClose: () => void }) {
  const claim = alertClaim(a)
  const src = alertSource(a)
  return (
    <div className="pointer-events-none absolute inset-x-3 top-3 flex justify-center">
      <div
        role="alert"
        className="pointer-events-auto flex max-w-2xl items-start gap-3 rounded-lg px-4 py-3 text-white shadow-2xl ring-1 ring-white/20 backdrop-blur"
        style={{ background: `color-mix(in oklch, ${SEV_VAR[a.severity]} 82%, black)` }}
      >
        <AlertTriangle className="mt-0.5 size-5 shrink-0" />
        <div className="flex min-w-0 flex-col gap-1">
          <div className="font-bold">
            <Bidi text={a.title_he} />
          </div>
          <div className="flex flex-wrap items-center gap-x-2 text-sm text-white/90">
            {claim && (
              <span dir="ltr" className="inline-flex items-center gap-1">
                <Radio className="size-3.5" />“{claim.quote}”
              </span>
            )}
            <span className="font-bold">≠</span>
            <span className="inline-flex items-center gap-1">
              {src === 'camera' ? <Cctv className="size-3.5" /> : null}
              {SOURCE_HE[src]}: {alertObserved(a, sc)}
            </span>
          </div>
        </div>
        <button type="button" onClick={onClose} className="rounded p-0.5 hover:bg-white/15" aria-label="סגור">
          <X className="size-4" />
        </button>
      </div>
    </div>
  )
}

export default function Cockpit({
  sc,
  t,
  videoRef,
  onSeek,
  freshId,
  onDismissFresh,
  expandedId,
  onToggle,
}: {
  sc: Scenario
  t: number
  videoRef: React.RefObject<HTMLVideoElement | null>
  onSeek: (t: number) => void
  freshId: string | null
  onDismissFresh: () => void
  expandedId: string | null
  onToggle: (id: string) => void
}) {
  const txs = sc.transcript.filter((x) => x.start <= t)
  // the latest transmission that has started and is still on air (or just ended)
  const speaking = [...sc.transcript].reverse().find((x) => x.start <= t && t <= x.end + 1.2)
  const alerts = sc.alerts.filter((a) => a.fire_reel_t <= t).slice().reverse()
  const open = alerts.filter((a) => statusAt(a, t) === 'open').length
  const orders = txs.flatMap((x) => x.comms.filter((c) => c.order))
  const okFirst = orders.filter((c) => c.readback === 'ok').length
  const seg = segmentAt(sc, t)
  const inc = incidentAt(sc, t)
  const zone = inc ? sc.zones[inc.zone] : null
  const inClip = seg?.type === 'clip'
  const occ = inc ? sc.occupancy.find((o) => o.incident === inc.id && o.reel_t0 <= t && t < o.reel_t1) : null
  const fresh = freshId ? sc.alerts.find((a) => a.id === freshId) : null
  // transmissions that a camera alert has already contradicted
  const contradicted = new Set(alerts.filter((a) => a.type === 'zone').map((a) => alertClaim(a)?.tx))
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' })
  }, [txs.length])

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_400px]">
      {/* camera + radio captions + timeline */}
      <Card className="gap-3 py-3">
        <CardHeader className="flex flex-wrap items-center gap-2 px-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <Cctv className="size-4 text-muted-foreground" />
            <span className="mono text-muted-foreground">{sc.camera}</span>
            {zone && <span>{zone.label_he}</span>}
          </CardTitle>
          <div className="ms-auto flex flex-wrap gap-2">
            <Stat icon={Users} value={inClip && zone ? (occ?.people ?? 0) : '–'} label="באזור" />
            <Stat icon={Bell} value={open} label="פתוחות" tone={open ? 'var(--sev-high)' : undefined} />
            <Stat icon={Radio} value={`${okFirst}/${orders.length}`} label="חזרות תקינות" />
          </div>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 px-3">
          <div className="relative overflow-hidden rounded-lg bg-black">
            <video
              ref={videoRef}
              src={media(sc.media.reel)}
              poster={media('work/reel/poster.jpg')}
              controls
              playsInline
              preload="auto"
              className="block aspect-video w-full"
            />
            {seg?.type === 'card' && seg.incident && (
              <div className="absolute start-3 top-3 rounded-md bg-black/70 px-2.5 py-1 text-sm">{seg.text_he || seg.text}</div>
            )}
            {fresh && <AlertBanner a={fresh} sc={sc} onClose={onDismissFresh} />}
            {speaking && (
              <div className="pointer-events-none absolute inset-x-0 bottom-14 flex justify-center px-6">
                <div className="flex max-w-[85%] flex-col items-center gap-0.5 rounded-lg bg-black/75 px-4 py-2 text-center backdrop-blur-sm">
                  <div className="flex items-center gap-1.5 text-xs text-white/70">
                    <Radio className="size-3.5" style={{ color: speaking.role === 'control' ? 'var(--radio)' : 'var(--radio-field)' }} />
                    <span className="font-semibold text-white">{speaking.role === 'control' ? 'חדר בקרה' : speaking.speaker}</span>
                    <span className="mono">{speaking.clock}</span>
                  </div>
                  <div dir="ltr" className="text-lg leading-snug font-medium text-white">
                    “{speaking.text}”
                  </div>
                  {glossHe(speaking, sc) && <div className="text-sm text-white/75">{glossHe(speaking, sc)}</div>}
                </div>
              </div>
            )}
          </div>
          <Timeline sc={sc} t={t} onSeek={onSeek} />
          <p dir="ltr" className="text-[11px] leading-snug text-muted-foreground">
            {sc.credit}
          </p>
        </CardContent>
      </Card>

      {/* alerts + radio log */}
      <div className="flex min-h-0 flex-col gap-4 xl:max-h-[calc(100vh-7rem)]">
        <Card className="min-h-0 flex-1 gap-2 py-3">
          <CardHeader className="flex items-center gap-2 px-3">
            <CardTitle className="text-base">התראות</CardTitle>
            {alerts.length > 0 && <Badge variant="secondary">{alerts.length}</Badge>}
          </CardHeader>
          <CardContent className="min-h-0 flex-1 overflow-y-auto px-3">
            {alerts.length === 0 ? (
              <div className="grid h-24 place-items-center text-sm text-muted-foreground">אין התראות</div>
            ) : (
              <div className="flex flex-col gap-2">
                {alerts.map((a) => (
                  <AlertCard
                    key={a.id}
                    a={a}
                    sc={sc}
                    t={t}
                    fresh={a.id === freshId}
                    expanded={a.id === expandedId}
                    onToggle={() => onToggle(a.id)}
                    onSeek={onSeek}
                  />
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="max-h-80 min-h-0 gap-2 py-3">
          <CardHeader className="flex items-center gap-2 px-3">
            <CardTitle className="text-base">קשר</CardTitle>
            <span className="ms-auto text-xs text-muted-foreground">
              {sc.asr.engine === 'script' ? 'תסריט' : `תמלול מקומי · ${sc.asr.model}`}
            </span>
          </CardHeader>
          <CardContent ref={listRef} className="min-h-0 flex-1 overflow-y-auto px-2">
            {txs.length === 0 && <div className="grid h-16 place-items-center text-sm text-muted-foreground">ממתין לשידור…</div>}
            {txs.map((x) => {
              const rb = readbackOf(x)
              const bad = contradicted.has(x.id)
              return (
                <button
                  key={x.id}
                  type="button"
                  onClick={() => onSeek(x.start - 0.2)}
                  title={glossHe(x, sc)}
                  className={cn(
                    'flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-start hover:bg-muted/60',
                    speaking?.id === x.id && 'bg-[var(--radio-bg)]',
                  )}
                >
                  <span className="mono mt-0.5 w-14 shrink-0 text-xs text-muted-foreground">{x.clock}</span>
                  <span
                    className="mt-0.5 w-12 shrink-0 text-xs font-semibold"
                    style={{ color: x.role === 'control' ? 'var(--radio)' : 'var(--radio-field)' }}
                  >
                    {x.role === 'control' ? 'בקרה' : x.speaker}
                  </span>
                  <span dir="ltr" className="flex-1 text-start text-[13px] leading-snug">
                    {x.text}
                  </span>
                  <span className="mt-0.5 w-4 shrink-0">
                    {bad ? (
                      <Cctv className="size-4" style={{ color: 'var(--sev-high)' }} aria-label="המצלמה סותרת" />
                    ) : rb === 'missing' ? (
                      <X className="size-4" style={{ color: 'var(--sev-critical)' }} aria-label="אין חזרה" />
                    ) : rb ? (
                      <Check className="size-4" style={{ color: 'var(--ok)' }} aria-label="חזרה תקינה" />
                    ) : null}
                  </span>
                </button>
              )
            })}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
