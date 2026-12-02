import { media } from './api'
import Bidi from './Bidi'
import type { Alert, Scenario } from './types'
import { SEV_HE, STATUS_HE, ruleLabel } from './util'

export function statusAt(a: Alert, t: number): Alert['status'] {
  if (a.status === 'resolved' && a.resolved_reel_t != null && a.resolved_reel_t <= t) return 'resolved'
  if (a.status === 'handled' && a.updates.length && a.updates[0].reel_t <= t) return 'handled'
  return 'open'
}

export default function AlertCard({
  a,
  sc,
  t,
  fresh,
  onSeek,
}: {
  a: Alert
  sc: Scenario
  t: number
  fresh: boolean
  onSeek: (t: number) => void
}) {
  const st = statusAt(a, t)
  const inc = sc.incidents[a.incident]
  return (
    <article className={`alert sev-${a.severity} st-${st} ${fresh ? 'fresh' : ''}`}>
      <header>
        <span className={`sev sev-${a.severity}`}>{SEV_HE[a.severity]}</span>
        <span className="mono dim">{a.id}</span>
        <span className="mono">{a.clock}</span>
        <span className={`status status-${st}`}>{STATUS_HE[st]}</span>
      </header>
      <h3>
        <Bidi text={a.title_he} />
      </h3>
      <div className="dim small">{inc.title_he || inc.title}</div>
      <div className="rules">
        {a.rules.map((r) => (
          <span key={r} className={`rule ${r.startsWith('LSR') ? 'iogp' : ''}`}>
            {ruleLabel(sc, r)}
          </span>
        ))}
      </div>
      <ul className="checks">
        {a.checks.map((c, i) => (
          <li key={i} className={c.ok === false ? 'bad' : c.ok ? 'ok' : 'info'}>
            <span className="mark" aria-hidden>
              {c.ok === false ? '✕' : c.ok ? '✓' : '•'}
            </span>
            <span>
              <Bidi text={c.text_he} />
            </span>
          </li>
        ))}
      </ul>
      {a.updates.filter((u) => u.reel_t <= t).length > 0 && (
        <ul className="updates">
          {a.updates
            .filter((u) => u.reel_t <= t)
            .map((u, i) => (
              <li key={i}>
                <span className="mono dim">{u.clock}</span> <Bidi text={u.text_he} />
              </li>
            ))}
        </ul>
      )}
      <div className="evidence">
        {a.evidence.vision.map((v, i) => (
          <button key={`v${i}`} className="ev video" onClick={() => onSeek(v.reel_t0)} title="הצג את קטע הווידאו">
            {v.thumb && <img src={media(v.thumb)} alt="" />}
            <span>▶ וידאו</span>
          </button>
        ))}
        {a.evidence.radio.map((r) => (
          <button key={r.tx} className="ev radio" onClick={() => onSeek(r.reel_t - 0.2)} title={r.quote}>
            ▶ <span className="mono">{r.clock}</span> {r.speaker}
          </button>
        ))}
        {a.evidence.permits.map((p) => (
          <span key={p.id} className="ev permit" title={p.work}>
            {p.id} · {p.status}
          </span>
        ))}
      </div>
    </article>
  )
}
