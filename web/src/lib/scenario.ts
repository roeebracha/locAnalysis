// Presentation helpers over the fused scenario. No decisions here: alerts come from the rules engine (fuse.py);
// these functions only pick what to show and phrase it briefly in Hebrew.
import type { Alert, Scenario, Tx } from '../types'

export const SEV_HE: Record<Alert['severity'], string> = { critical: 'קריטי', high: 'גבוה', medium: 'בינוני', info: 'מידע' }
export const STATUS_HE: Record<Alert['status'], string> = { open: 'פתוחה', resolved: 'נפתרה', handled: 'טופלה' }

/** Severity colour tokens (defined in index.css). */
export const SEV_VAR: Record<Alert['severity'], string> = {
  critical: 'var(--sev-critical)',
  high: 'var(--sev-high)',
  medium: 'var(--sev-medium)',
  info: 'var(--sev-info)',
}

const ACT_HE: Record<string, string> = { close: 'לסגור', open: 'לפתוח', stop: 'לעצור', start: 'להפעיל', isolate: 'לבודד' }
const ACTING_HE: Record<string, string> = { close: 'סוגר', open: 'פותח', stop: 'עוצר', start: 'מפעיל', isolate: 'מבודד' }

export function zoneLabel(sc: Scenario, z?: string | null) {
  return (z && sc.zones[z]?.label_he) || z || ''
}

/** Equipment tag -> Hebrew zone label when a zone owns it (PRESS 3 -> מכבש 3), else the tag (V-205). */
export function itemLabel(sc: Scenario, item?: string | null) {
  if (!item) return ''
  const z = Object.values(sc.zones).find((x) => x.equipment === item)
  return z?.label_he || item
}

/** One short Hebrew line: what this transmission means. */
export function glossHe(tx: Tx, sc: Scenario): string {
  const out: string[] = []
  for (const s of tx.statements) {
    const what = itemLabel(sc, s.item)
    if (s.kind === 'operate_order') out.push(`${ACT_HE[s.action ?? ''] ?? s.action} ${what}`)
    if (s.kind === 'operate_readback') out.push(`${ACTING_HE[s.action ?? ''] ?? s.action} ${what}`)
    if (s.kind === 'location_order') out.push('ללכת במעבר הולכי הרגל')
    if (s.kind === 'location_claim') out.push('אני במעבר הולכי הרגל')
    if (s.kind === 'staffing_order') out.push(`${s.people} אנשים ב${zoneLabel(sc, s.zone)}`)
    if (s.kind === 'staffing_claim') out.push(`${s.people} אנשים ב${zoneLabel(sc, s.zone)}`)
    if (s.kind === 'keep_out_order') out.push(`לא להיכנס ל${zoneLabel(sc, s.zone)}`)
    if (s.kind === 'readback_request') out.push('חזור על הפקודה')
    if (s.kind === 'equipment_state' && s.state === 'running') out.push(`${what} בתנועה`)
    if (s.kind === 'ack_only') out.push('"קיבלתי" בלי לחזור על הפקודה')
  }
  return [...new Set(out)].join(' · ')
}

/** Read-back outcome of a transmission, if it answers an order. */
export function readbackOf(tx: Tx): 'ok' | 'late' | 'missing' | null {
  const c = tx.comms.find((x) => x.readback_of)
  if (!c) return null
  if (c.ok === false) return 'missing'
  return c.late ? 'late' : 'ok'
}

export type Source = 'camera' | 'register' | 'radio'
export const SOURCE_HE: Record<Source, string> = { camera: 'מצלמה', register: 'מרשם היתרים', radio: 'קשר' }

export function alertSource(a: Alert): Source {
  return a.type === 'zone' ? 'camera' : a.type === 'permit' ? 'register' : 'radio'
}

/** The radio transmission the alert checks: the last one heard before it fired. */
export function alertClaim(a: Alert) {
  const before = a.evidence.radio.filter((r) => r.reel_t <= a.fire_reel_t + 0.01)
  return before[before.length - 1] ?? a.evidence.radio[0] ?? null
}

/** People in the alert's zone when it fired (camera count). */
export function peopleAt(sc: Scenario, zone: string | null | undefined, t: number) {
  const o = sc.occupancy.find((x) => x.zone === zone && x.reel_t0 <= t && t < x.reel_t1)
  return o?.people ?? null
}

/** What the other source shows, in a few words. */
export function alertObserved(a: Alert, sc: Scenario): string {
  if (a.type === 'zone') {
    const z = a.zone ? sc.zones[a.zone] : null
    if (z?.kind === 'vehicle_lane') return `אדם ב${z.label_he}`
    const n = peopleAt(sc, a.zone, a.fire_reel_t)
    return `${n ?? '?'} ${n === 1 ? 'אדם' : 'אנשים'} ב${zoneLabel(sc, a.zone)}`
  }
  if (a.type === 'permit') return `אין היתר עבודה פעיל ל-${a.item}`
  return a.kind === 'NO_READBACK' ? 'אין חזרה על הפקודה' : 'החזרה לא תואמת את הפקודה'
}
