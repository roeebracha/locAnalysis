import { Bell, Cctv, Radio } from 'lucide-react'
import { SEV_VAR, alertClaim } from '@/lib/scenario'
import type { Scenario } from './types'

/** One time axis, three lanes: radio, camera (people in the monitored zone), alerts.
 *  A dashed line links each camera alert to the radio transmission it contradicts. */
export default function Timeline({ sc, t, onSeek }: { sc: Scenario; t: number; onSeek: (t: number) => void }) {
  const D = sc.duration
  const X = (s: number) => (s / D) * 1000
  const click = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    onSeek(((e.clientX - r.left) / r.width) * D)
  }
  const RADIO_Y = { control: 6, field: 18 }
  return (
    <div className="flex items-stretch gap-2" dir="ltr">
      <div className="flex w-6 flex-col justify-around text-muted-foreground" aria-hidden>
        <Radio className="size-3.5" />
        <Cctv className="size-3.5" />
        <Bell className="size-3.5" />
      </div>
      <svg
        viewBox="0 0 1000 96"
        preserveAspectRatio="none"
        onClick={click}
        role="img"
        aria-label="ציר זמן: קשר, מצלמה, התראות"
        className="h-24 flex-1 cursor-pointer rounded-md bg-muted/40 ring-1 ring-border"
      >
        {sc.segments
          .filter((s) => s.type === 'card')
          .map((s, i) => (
            <rect key={i} x={X(s.start)} y={0} width={X(s.end) - X(s.start)} height={96} fill="var(--background)" opacity={0.7} />
          ))}
        <line x1={0} x2={1000} y1={32} y2={32} stroke="var(--border)" />
        <line x1={0} x2={1000} y1={64} y2={64} stroke="var(--border)" />
        {sc.transcript.map((tx) => (
          <rect
            key={tx.id}
            x={X(tx.start)}
            y={RADIO_Y[tx.role]}
            width={Math.max(2, X(tx.end) - X(tx.start))}
            height={9}
            rx={2}
            fill={tx.role === 'control' ? 'var(--radio)' : 'var(--radio-field)'}
            opacity={tx.start <= t ? 1 : 0.35}
          />
        ))}
        {sc.occupancy
          .filter((o) => o.people > 0)
          .map((o, i) => {
            const z = sc.zones[o.zone]
            const need = z?.moving_equipment ? z.min_people_when_running || 2 : 0
            const bad = z?.kind === 'vehicle_lane' || (need && o.people < need)
            return (
              <rect
                key={i}
                x={X(o.reel_t0)}
                y={38}
                width={Math.max(1.5, X(o.reel_t1) - X(o.reel_t0))}
                height={20}
                fill={bad ? 'var(--sev-high)' : 'var(--ok)'}
                opacity={o.reel_t0 <= t ? 0.9 : 0.3}
              />
            )
          })}
        {sc.alerts
          .filter((a) => a.type === 'zone')
          .map((a) => {
            const c = alertClaim(a)
            if (!c) return null
            const x1 = X((c.reel_t + c.end) / 2)
            return (
              <line
                key={`l${a.id}`}
                x1={x1}
                y1={RADIO_Y[c.role] + 9}
                x2={X(a.fire_reel_t)}
                y2={48}
                stroke={SEV_VAR[a.severity]}
                strokeWidth={1.5}
                strokeDasharray="4 3"
                vectorEffect="non-scaling-stroke"
                opacity={a.fire_reel_t <= t ? 1 : 0.3}
              />
            )
          })}
        {sc.alerts.map((a) => {
          const x = X(a.fire_reel_t)
          return (
            <polygon
              key={a.id}
              points={`${x},70 ${x + 7},80 ${x},90 ${x - 7},80`}
              fill={SEV_VAR[a.severity]}
              opacity={a.fire_reel_t <= t ? 1 : 0.35}
            />
          )
        })}
        <line x1={X(t)} x2={X(t)} y1={0} y2={96} stroke="var(--foreground)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
      </svg>
    </div>
  )
}
