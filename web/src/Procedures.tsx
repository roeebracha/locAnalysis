import Bidi from './Bidi'
import type { Scenario } from './types'

type RuleX = Scenario['procedures'][number] & {
  engine_he?: string
  inputs?: string[]
  window_s?: number
  resolve_window_s?: number
  min_dwell_s?: number
}

const PARAM_HE: Record<string, string> = {
  window_s: 'חלון זמן (ש׳)',
  resolve_window_s: 'זמן לסגירה (ש׳)',
  min_dwell_s: 'משך מינימלי (ש׳)',
}

export default function Procedures({ sc, onSeek }: { sc: Scenario; onSeek: (t: number) => void }) {
  const rules = sc.procedures as RuleX[]
  const iogp = rules.filter((r) => r.source === 'IOGP').length
  const equipment = (sc as unknown as { equipment: { tag: string; type: string; description: string; requires_permit: boolean }[] }).equipment
  return (
    <div className="proc-wrap">
      <section className="proc-intro">
        <h2>מול מה המערכת בודקת</h2>
        <p>
          {rules.length} כללים: {iogp} מתוך IOGP Life-Saving Rules (Report 459, נוסח מקורי באנגלית), {rules.length - iogp} כללי אתר לדוגמה. כל כלל
          כאן מחובר לבדיקה דטרמיניסטית במנוע: מודלי הזיהוי (קול ווידאו) רק מחלצים עובדות, והכללים מחליטים. בפיילוט הכללים יוחלפו בנהלים ובהיתרים של האתר.
        </p>
      </section>

      <div className="proc-grid">
        {rules.map((r) => {
          const hits = sc.alerts.filter((a) => a.rules.includes(r.id))
          const params = Object.entries(PARAM_HE).filter(([k]) => r[k as keyof RuleX] != null)
          return (
            <article key={r.id} className="proc">
              <header>
                <span className="mono pid">{r.id}</span>
                <span className={`src ${r.source === 'IOGP' ? 'iogp' : ''}`}>{r.source === 'IOGP' ? 'IOGP' : 'כלל אתר (לדוגמה)'}</span>
                <h3>{r.title_he || r.title}</h3>
              </header>
              {r.source === 'IOGP' ? (
                <div className="iogp-box" dir="ltr">
                  <div className="iogp-title">
                    {r.iogp_rule} · <i>{r.iogp_statement}</i>
                  </div>
                  <ul>
                    {(r.iogp_bullets || []).map((b, i) => (
                      <li key={i}>{b}</li>
                    ))}
                  </ul>
                </div>
              ) : (
                <div className="rule-en" dir="ltr">
                  {r.title}: {r.text}
                </div>
              )}
              <h4>מה המערכת בודקת</h4>
              <p className="engine">{r.engine_he}</p>
              <div className="meta-row">
                {(r.inputs || []).map((x) => (
                  <span key={x} className="input">
                    {x}
                  </span>
                ))}
                {params.map(([k, label]) => (
                  <span key={k} className="param">
                    {label}: <b className="mono">{String(r[k as keyof RuleX])}</b>
                  </span>
                ))}
              </div>
              <div className="hits">
                {hits.length === 0 ? (
                  <span className="dim small">לא הופעל במשמרת הזו</span>
                ) : (
                  hits.map((a) => (
                    <button key={a.id} className={`hit sev-${a.severity}`} onClick={() => onSeek(Math.max(0, a.fire_reel_t - 4))}>
                      ▶ {a.id} · <span className="mono">{a.clock}</span> · <Bidi text={a.title_he} />
                    </button>
                  ))
                )}
              </div>
            </article>
          )
        })}
      </div>

      <section className="panel reg">
        <div className="panel-h">
          <h2>היתרי עבודה ובידודים</h2>
          <span className="dim small">נתוני הדגמה · בפיילוט: ממערכת ההיתרים של האתר</span>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>היתר</th>
                <th>ציוד</th>
                <th>עבודה</th>
                <th>סטטוס</th>
                <th>בידודים</th>
                <th>תנאים</th>
              </tr>
            </thead>
            <tbody>
              {sc.permits.map((p) => (
                <tr key={p.id}>
                  <td className="mono">{p.id}</td>
                  <td className="mono">{p.equipment.join(', ')}</td>
                  <td dir="ltr">
                    {p.work}
                    <div className="dim small">{p.type}</div>
                  </td>
                  <td className="mono">
                    {p.status_history.map((h, i) => (
                      <div key={i}>
                        {h.at.slice(0, 5)} {h.status}
                      </div>
                    ))}
                  </td>
                  <td dir="ltr">
                    {p.isolations.length === 0
                      ? '—'
                      : p.isolations.map((i) => (
                          <div key={i.id}>
                            {i.id} · {i.device} · {i.applied.slice(0, 5)}–{i.removed ? i.removed.slice(0, 5) : 'in place'}
                          </div>
                        ))}
                  </td>
                  <td dir="ltr">{p.conditions && p.conditions.length ? p.conditions.map((c) => <div key={c.text}>{c.text}</div>) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {equipment && (
        <section className="panel reg">
          <div className="panel-h">
            <h2>מרשם ציוד</h2>
            <span className="dim small">איזה פריט מחייב היתר</span>
          </div>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>תג</th>
                  <th>סוג</th>
                  <th>תיאור</th>
                  <th>מחייב היתר</th>
                </tr>
              </thead>
              <tbody>
                {equipment.map((e) => (
                  <tr key={e.tag}>
                    <td className="mono">{e.tag}</td>
                    <td>{e.type}</td>
                    <td dir="ltr">{e.description}</td>
                    <td>{e.requires_permit ? 'כן' : 'לא'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <p className="dim small" dir="ltr">
        IOGP Life-Saving Rules, Report 459 v3.0 (2018): titles, statements and bullets reproduced unamended; verify against the IOGP report before external use.
      </p>
    </div>
  )
}
