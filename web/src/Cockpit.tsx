import { useEffect, useRef } from 'react'
import AlertCard, { statusAt } from './AlertCard'
import { media } from './api'
import Timeline from './Timeline'
import type { Scenario, Tx } from './types'
import { incidentAt, segmentAt } from './util'

function tags(tx: Tx, sc: Scenario) {
  const zl = (z?: string | null) => (z && sc.zones[z] ? sc.zones[z].label_he : z || '')
  const out: { text: string; cls: string }[] = []
  for (const s of tx.statements) {
    if (s.kind === 'operate_order') out.push({ text: `פקודה: ${s.action} ${s.item}`, cls: 'order' })
    if (s.kind === 'location_order') out.push({ text: 'הנחיה: מעבר הולכי רגל', cls: 'order' })
    if (s.kind === 'staffing_order') out.push({ text: `הנחיה: ${s.people} ב${zl(s.zone)}`, cls: 'order' })
    if (s.kind === 'keep_out_order') out.push({ text: `הנחיה: לא להיכנס ל${zl(s.zone)}`, cls: 'order' })
    if (s.kind === 'readback_request') out.push({ text: 'בקשת חזרה', cls: 'info' })
    if (s.kind === 'equipment_state' && tx.role === 'control') out.push({ text: `${zl(Object.keys(sc.zones).find((k) => sc.zones[k].equipment === s.item)) || s.item} בתנועה`, cls: 'info' })
    if (s.kind === 'location_claim') out.push({ text: 'דיווח מיקום: מעבר הולכי רגל', cls: 'claim' })
    if (s.kind === 'staffing_claim') out.push({ text: `דיווח: ${s.people} ב${zl(s.zone)}`, cls: 'claim' })
  }
  for (const c of tx.comms) {
    if (c.readback_of && c.ok) out.push({ text: c.late ? 'read-back ✓ (באיחור)' : 'read-back ✓', cls: 'ok' })
    if (c.readback_of && c.ok === false) out.push({ text: 'אין read-back', cls: 'bad' })
  }
  return out
}

export default function Cockpit({
  sc,
  t,
  videoRef,
  onSeek,
  freshId,
}: {
  sc: Scenario
  t: number
  videoRef: React.RefObject<HTMLVideoElement | null>
  onSeek: (t: number) => void
  freshId: string | null
}) {
  const txs = sc.transcript.filter((x) => x.start <= t)
  const speaking = sc.transcript.find((x) => x.start <= t && t <= x.end + 0.3)
  const alerts = sc.alerts.filter((a) => a.fire_reel_t <= t).slice().reverse()
  const open = alerts.filter((a) => statusAt(a, t) === 'open').length
  const orders = txs.flatMap((x) => x.comms.filter((c) => c.order))
  const okFirst = orders.filter((c) => c.readback === 'ok').length
  const seg = segmentAt(sc, t)
  const inc = incidentAt(sc, t)
  const zone = inc ? sc.zones[inc.zone] : null
  const occ = inc ? sc.occupancy.find((o) => o.incident === inc.id && o.reel_t0 <= t && t < o.reel_t1) : null
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' })
  }, [txs.length])

  return (
    <>
      <section className="kpis" aria-label="מדדי משמרת">
        <div className="kpi">
          <div className="label">התראות</div>
          <div className="val">
            <b style={{ color: open ? '#FF8A3D' : undefined }}>{alerts.length}</b>
            <span>{open} פתוחות</span>
          </div>
        </div>
        <div className="kpi">
          <div className="label">פקודות עם read-back</div>
          <div className="val">
            <b>
              {okFirst}/{orders.length}
            </b>
            <span>בפעם הראשונה</span>
          </div>
        </div>
        <div className="kpi">
          <div className="label">מצלמה {sc.camera}</div>
          <div className="val">
            <b>{zone ? (occ?.people ?? 0) : '–'}</b>
            <span>{zone ? `אנשים ב${zone.label_he} עכשיו` : 'אין קטע וידאו'}</span>
          </div>
        </div>
        <div className="kpi">
          <div className="label">עיבוד מקומי</div>
          <div className="val">
            <b>100%</b>
            <span>שמע ווידאו לא יוצאים מהמתקן</span>
          </div>
        </div>
      </section>

      <div className="grid">
        <section className="panel transcript">
          <div className="panel-h">
            <h2>תמלול קשר</h2>
            {speaking ? (
              <span className="live">
                <i />
                משדר: {speaking.speaker}
              </span>
            ) : (
              <span className="dim small">
                {sc.asr.engine === 'script' ? 'תמלול: תסריט (ASR לא הורץ)' : `ASR מקומי · ${sc.asr.model}`}
              </span>
            )}
          </div>
          <div className="lines" ref={listRef}>
            {txs.length === 0 && <div className="empty">ממתין לשידור בקשר…</div>}
            {txs.map((x) => (
              <div key={x.id} className={`line ${x.role} ${speaking?.id === x.id ? 'now' : ''}`}>
                <div className="meta">
                  <span className="mono dim">{x.clock}</span>
                  <span className={`who ${x.role}`}>{x.speaker}</span>
                  {tags(x, sc).map((g, i) => (
                    <span key={i} className={`tag ${g.cls}`}>
                      {g.text}
                    </span>
                  ))}
                </div>
                <div className="text" dir="ltr">
                  {x.text}
                </div>
                {x.confidence != null && <div className="conf mono">ASR {Math.round(x.confidence * 100)}%</div>}
              </div>
            ))}
          </div>
        </section>

        <section className="panel video">
          <div className="panel-h">
            <h2>
              מצלמה <span className="mono dim">{sc.camera}</span>
              {zone && <> · {zone.label_he}</>}
            </h2>
            <div className="dim small chips">
              <span>זיהוי ומעקב אנשים</span>
              <span>אזורים מנוטרים</span>
              <span>טשטוש פנים</span>
            </div>
          </div>
          <div className="player">
            <video ref={videoRef} src={media(sc.media.reel)} poster={media('work/reel/poster.jpg')} controls playsInline preload="auto" />
            {seg?.type === 'card' && seg.incident && <div className="card-note">{seg.text_he || seg.text}</div>}
          </div>
          <Timeline sc={sc} t={t} onSeek={onSeek} />
        </section>

        <section className="panel alerts">
          <div className="panel-h">
            <h2>התראות</h2>
            <span className="dim small">קשר × מצלמה × היתרים × נהלים</span>
          </div>
          <div className="alert-list">
            {alerts.length === 0 && <div className="empty">אין התראות עדיין</div>}
            {alerts.map((a) => (
              <AlertCard key={a.id} a={a} sc={sc} t={t} fresh={a.id === freshId} onSeek={onSeek} />
            ))}
          </div>
        </section>
      </div>
    </>
  )
}
