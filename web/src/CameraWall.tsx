import { AlertTriangle, Pause, Play, Radio, Volume2, VolumeX, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { media } from './api'
import Bidi from './Bidi'
import Timeline from './Timeline'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { SEV_VAR, SOURCE_HE, alertClaim, alertObserved, alertSource, glossHe } from '@/lib/scenario'
import type { Alert, Scenario } from './types'
import { clockAt } from './util'

/** When the detection layer is shown on the event camera: around each camera alert, until it is handled or the person leaves. */
export function overlayWindows(sc: Scenario) {
  return sc.alerts
    .filter((a) => a.type === 'zone')
    .map((a) => {
      const v = a.evidence.vision[0]
      const after = (a.updates[0]?.reel_t ?? a.fire_reel_t + 4) + 2
      return { id: a.id, t0: a.fire_reel_t - 1, t1: Math.min(v?.reel_t1 ?? a.fire_reel_t + 6, after) }
    })
}

/** Camera name + clock, like an NVR's on-screen display. */
function Osd({ cam, clock, alert }: { cam: string; clock: string; alert?: boolean }) {
  return (
    <div className="mono pointer-events-none absolute start-2 top-2 flex items-center gap-1.5 rounded bg-black/60 px-1.5 py-0.5 text-[11px] text-white/90">
      <span className={cn('size-1.5 rounded-full', alert ? 'bg-[var(--sev-critical)]' : 'bg-red-500/80')} />
      {cam} <span className="text-white/70">{clock}</span>
    </div>
  )
}

function StatusStrip({ sc, t, fresh, onClose }: { sc: Scenario; t: number; fresh: Alert | null; onClose: () => void }) {
  if (fresh) {
    const claim = alertClaim(fresh)
    return (
      <div
        role="alert"
        className="flex min-h-14 items-center gap-3 rounded-lg px-3 py-2 text-white"
        style={{ background: `color-mix(in oklch, ${SEV_VAR[fresh.severity]} 70%, black)` }}
      >
        <AlertTriangle className="size-5 shrink-0" />
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="font-semibold">
            <Bidi text={fresh.title_he} />
          </span>
          <span className="flex min-w-0 flex-wrap items-center gap-x-2 text-sm text-white/90">
            {claim && (
              <span dir="ltr" className="truncate">
                “{claim.quote}”
              </span>
            )}
            <b>≠</b>
            <span>
              {SOURCE_HE[alertSource(fresh)]}: {alertObserved(fresh, sc)}
            </span>
          </span>
        </div>
        <button type="button" onClick={onClose} className="rounded p-1 hover:bg-white/15" aria-label="סגור">
          <X className="size-4" />
        </button>
      </div>
    )
  }
  const tx = [...sc.transcript].reverse().find((x) => x.start <= t && t <= x.end + 1.2)
  return (
    <div className="flex min-h-14 items-center gap-3 rounded-lg bg-muted/40 px-3 py-2">
      <Radio
        className={cn('size-4 shrink-0', !tx && 'text-muted-foreground')}
        style={tx ? { color: tx.role === 'control' ? 'var(--radio)' : 'var(--radio-field)' } : undefined}
      />
      {tx ? (
        <div className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-3">
          <span className="text-xs font-semibold text-muted-foreground">{tx.role === 'control' ? 'חדר בקרה' : tx.speaker}</span>
          <span dir="ltr" className="text-[15px] font-medium">
            “{tx.text}”
          </span>
          <span className="text-sm text-muted-foreground">{glossHe(tx, sc)}</span>
        </div>
      ) : (
        <span className="text-sm text-muted-foreground">ערוץ קשר שקט</span>
      )}
    </div>
  )
}

export default function CameraWall({
  sc,
  t,
  videoRef,
  onSeek,
  fresh,
  onDismissFresh,
}: {
  sc: Scenario
  t: number
  videoRef: React.RefObject<HTMLVideoElement | null>
  onSeek: (t: number) => void
  fresh: Alert | null
  onDismissFresh: () => void
}) {
  const layerRef = useRef<HTMLVideoElement | null>(null)
  const bgRefs = useRef<(HTMLVideoElement | null)[]>([])
  const [playing, setPlaying] = useState(false)
  const [muted, setMuted] = useState(false)
  const clean = sc.media.reel_clean
  const windows = overlayWindows(sc)
  const layerOn = !!clean && windows.some((w) => t >= w.t0 && t <= w.t1)
  const clock = clockAt(sc, t)
  const cams = sc.wall?.cameras ?? []

  // main video drives everything: play state for the background cameras and the detection layer
  useEffect(() => {
    const m = videoRef.current
    if (!m) return
    const onPlay = () => {
      setPlaying(true)
      bgRefs.current.forEach((v) => v?.play().catch(() => {}))
    }
    const onPause = () => {
      setPlaying(false)
      bgRefs.current.forEach((v) => v?.pause())
      layerRef.current?.pause()
    }
    m.addEventListener('play', onPlay)
    m.addEventListener('pause', onPause)
    return () => {
      m.removeEventListener('play', onPlay)
      m.removeEventListener('pause', onPause)
    }
  }, [videoRef])

  // detection layer: same timing as the clean reel, kept in step while it is shown
  useEffect(() => {
    const m = videoRef.current
    const a = layerRef.current
    if (!m || !a) return
    if (layerOn) {
      if (Math.abs(a.currentTime - m.currentTime) > 0.15) a.currentTime = m.currentTime
      if (!m.paused && a.paused) a.play().catch(() => {})
    } else if (!a.paused) a.pause()
  }, [t, layerOn, videoRef])

  // space bar plays / pauses (presenter control)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      if (e.code !== 'Space' || tag === 'INPUT' || tag === 'TEXTAREA') return
      e.preventDefault()
      const m = videoRef.current
      if (m) (m.paused ? m.play() : m.pause())?.catch?.(() => {})
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [videoRef])

  const toggle = () => {
    const m = videoRef.current
    if (!m) return
    if (m.paused) m.play().catch(() => {})
    else m.pause()
  }

  return (
    <div className="flex flex-col gap-3">
      <div className={cn('grid gap-2', cams.length ? 'grid-cols-3 grid-rows-2' : 'grid-cols-1')}>
        <div
          className={cn(
            'relative overflow-hidden rounded-lg bg-black ring-2 ring-transparent transition-shadow',
            cams.length && 'col-span-2 row-span-2',
            layerOn && 'ring-[var(--sev-critical)]',
          )}
        >
          <video
            ref={videoRef}
            src={media(clean || sc.media.reel)}
            poster={media(clean ? 'work/reel/poster_clean.jpg' : 'work/reel/poster.jpg')}
            playsInline
            preload="auto"
            muted={muted}
            onClick={toggle}
            className="block aspect-video w-full cursor-pointer"
          />
          {clean && (
            <video
              ref={layerRef}
              src={media(sc.media.reel)}
              muted
              playsInline
              preload="auto"
              aria-hidden
              className={cn(
                'pointer-events-none absolute inset-0 block aspect-video w-full transition-opacity duration-300',
                layerOn ? 'opacity-100' : 'opacity-0',
              )}
            />
          )}
          <Osd cam={sc.camera} clock={clock} alert={layerOn} />
          {!playing && (
            <button
              type="button"
              onClick={toggle}
              className="absolute inset-0 grid place-items-center bg-black/25"
              aria-label="נגן"
            >
              <span className="grid size-14 place-items-center rounded-full bg-black/60 ring-1 ring-white/25">
                <Play className="size-6 fill-white text-white" />
              </span>
            </button>
          )}
        </div>
        {cams.map((c, i) => (
          <div key={c.cam} className="relative overflow-hidden rounded-lg bg-black">
            <video
              ref={(el) => {
                bgRefs.current[i] = el
              }}
              src={media(c.video)}
              muted
              loop
              playsInline
              preload="auto"
              className="block aspect-video h-full w-full object-cover"
            />
            <Osd cam={c.cam} clock={clock} />
          </div>
        ))}
      </div>

      <StatusStrip sc={sc} t={t} fresh={fresh} onClose={onDismissFresh} />

      <div className="flex items-center gap-2">
        <Button variant="secondary" size="icon" onClick={toggle} aria-label={playing ? 'השהה' : 'נגן'}>
          {playing ? <Pause /> : <Play />}
        </Button>
        <Button variant="ghost" size="icon" onClick={() => setMuted(!muted)} aria-label="קול">
          {muted ? <VolumeX /> : <Volume2 />}
        </Button>
        <div className="min-w-0 flex-1">
          <Timeline sc={sc} t={t} onSeek={onSeek} />
        </div>
      </div>
    </div>
  )
}
