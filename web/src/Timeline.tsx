import type { Scenario } from './types'

const SEV_COLOR: Record<string, string> = { critical: '#FF5C5C', high: '#FF8A3D', medium: '#F2C14E', info: '#5AA9FF' }

/** Three lanes on one time axis: radio (control / field), camera (people in the monitored zone), alerts. */
export default function Timeline({ sc, t, onSeek }: { sc: Scenario; t: number; onSeek: (t: number) => void }) {
  const D = sc.duration
  const X = (s: number) => (s / D) * 1000
  const click = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    onSeek(((e.clientX - r.left) / r.width) * D)
  }
  return (
    <div className="timeline" dir="ltr">
      <div className="tl-labels">
        <span>קשר</span>
        <span>מצלמה</span>
        <span>התראות</span>
      </div>
      <svg viewBox="0 0 1000 96" preserveAspectRatio="none" onClick={click} role="img" aria-label="ציר זמן: קשר, מצלמה, התראות">
        {sc.segments
          .filter((s) => s.type === 'card')
          .map((s, i) => (
            <rect key={i} x={X(s.start)} y={0} width={X(s.end) - X(s.start)} height={96} fill="#0E141B" />
          ))}
        <line x1={0} x2={1000} y1={32} y2={32} stroke="#1F2937" />
        <line x1={0} x2={1000} y1={64} y2={64} stroke="#1F2937" />
        {sc.transcript.map((tx) => (
          <rect
            key={tx.id}
            x={X(tx.start)}
            y={tx.role === 'control' ? 5 : 17}
            width={Math.max(2, X(tx.end) - X(tx.start))}
            height={10}
            rx={2}
            fill={tx.role === 'control' ? '#5AA9FF' : '#9AA7B4'}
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
                fill={bad ? '#FF8A3D' : '#3FB950'}
                opacity={o.reel_t0 <= t ? 0.9 : 0.3}
              />
            )
          })}
        {sc.alerts.map((a) => (
          <g key={a.id} opacity={a.fire_reel_t <= t ? 1 : 0.35}>
            <polygon
              points={`${X(a.fire_reel_t)},70 ${X(a.fire_reel_t) + 7},80 ${X(a.fire_reel_t)},90 ${X(a.fire_reel_t) - 7},80`}
              fill={SEV_COLOR[a.severity]}
            />
          </g>
        ))}
        <line x1={X(t)} x2={X(t)} y1={0} y2={96} stroke="#E6EDF3" strokeWidth={2} vectorEffect="non-scaling-stroke" />
      </svg>
    </div>
  )
}
