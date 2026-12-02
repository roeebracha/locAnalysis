import { useState } from 'react'
import { makeReport, media } from './api'
import Bidi from './Bidi'
import type { Report } from './types'

export default function ReportView({ onSeek }: { onSeek: (t: number) => void }) {
  const [rep, setRep] = useState<Report | null>(null)
  const [busy, setBusy] = useState(false)
  const [useLlm, setUseLlm] = useState(true)

  async function go() {
    setBusy(true)
    try {
      setRep(await makeReport(useLlm))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="report-wrap">
      <div className="report-bar no-print">
        <button className="primary" onClick={go} disabled={busy}>
          {busy ? 'מפיק דוח…' : rep ? 'הפק מחדש' : 'הפק דוח למנהל משמרת הבטיחות'}
        </button>
        <label className="small dim">
          <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} /> סיכום מילולי ע״י המודל המקומי
        </label>
        {rep && <button onClick={() => window.print()}>הדפס / PDF</button>}
      </div>
      {!rep && !busy && (
        <div className="empty big">הדוח נבנה מהנתונים של המשמרת: כל ממצא מגובה בציטוט מהקשר, בקטע וידאו, ברשומת היתר ובכלל שהופר.</div>
      )}
      {rep && (
        <article className="report">
          <header>
            <div>
              <h1>{rep.title_he}</h1>
              <div className="dim">{rep.audience_he}</div>
            </div>
            <dl>
              <dt>אתר</dt>
              <dd>{rep.site}</dd>
              <dt>תאריך</dt>
              <dd className="mono">{rep.date}</dd>
              <dt>טווח</dt>
              <dd className="mono">{rep.period}</dd>
              <dt>הופק</dt>
              <dd className="mono">{rep.generated_at}</dd>
            </dl>
          </header>

          <h2>סיכום</h2>
          <p className="narrative">
            <Bidi text={rep.narrative || ''} />
          </p>
          <div className="dim small">{rep.narrative_source?.startsWith('llm') ? `נוסח ע״י ${rep.narrative_source.replace('llm:', '')} (מקומי) מתוך הממצאים` : 'נוסח אוטומטית מתוך הממצאים'}</div>
          <ul>
            {rep.summary_points.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>

          <h2>ממצאים</h2>
          {rep.alerts.map((a) => (
            <section key={a.id} className={`finding sev-${a.severity}`}>
              <h3>
                <span className={`sev sev-${a.severity}`}>{a.severity_he}</span> {a.id} · <span className="mono">{a.clock}</span> · <Bidi text={a.title_he} />
                <span className={`status status-${a.status}`}>{a.status_he}</span>
              </h3>
              <div className="dim small">
                {a.incident} · {a.rules.map((r) => `${r.id} ${r.name}`).join(' · ')}
              </div>
              <div className="cols">
                <div>
                  <h4>מה נבדק</h4>
                  <ul className="checks">
                    {a.findings.map((f, i) => (
                      <li key={i} className={f.ok === false ? 'bad' : f.ok ? 'ok' : 'info'}>
                        <span className="mark">{f.ok === false ? '✕' : f.ok ? '✓' : '•'}</span>
                        <span>
                          <Bidi text={f.text_he} />
                        </span>
                      </li>
                    ))}
                  </ul>
                  {a.actions_taken.length > 0 && (
                    <>
                      <h4>מה נעשה</h4>
                      <ul>
                        {a.actions_taken.map((x, i) => (
                          <li key={i}>
                            <Bidi text={x} />
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                </div>
                <div>
                  <h4>ראיות</h4>
                  <ul className="quotes" dir="ltr">
                    {a.radio.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                  {a.video.map((v, i) => (
                    <button key={i} className="thumb no-print-btn" onClick={() => onSeek(v.reel_t0)}>
                      {v.thumb && <img src={media(v.thumb)} alt="תמונה מהמצלמה" />}
                    </button>
                  ))}
                </div>
              </div>
            </section>
          ))}

          {rep.open_items.length > 0 && (
            <>
              <h2>פתוח לטיפול</h2>
              <ul>
                {rep.open_items.map((o) => (
                  <li key={o.alert}>
                    {o.alert} · {o.text_he}
                  </li>
                ))}
              </ul>
            </>
          )}
          <h2>המלצות</h2>
          <ul>
            {rep.recommendations.map((r) => (
              <li key={r.rule}>
                <b className="mono">{r.rule}</b> · {r.text_he}
              </li>
            ))}
          </ul>
          <h2>מקורות ומגבלות</h2>
          <ul className="small">
            {rep.sources_he.map((s, i) => (
              <li key={`s${i}`}>{s}</li>
            ))}
            {rep.limitations_he.map((s, i) => (
              <li key={`l${i}`}>{s}</li>
            ))}
          </ul>
          <p className="credit small dim" dir="ltr">
            {rep.credit}
          </p>
        </article>
      )}
    </div>
  )
}
