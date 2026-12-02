import type { Alert, Incident, Scenario } from './types'

export const SEV_HE: Record<string, string> = { critical: 'קריטי', high: 'גבוה', medium: 'בינוני', info: 'מידע' }
export const STATUS_HE: Record<string, string> = { open: 'פתוחה', resolved: 'נפתרה', handled: 'טופלה' }

export function hmsToS(h: string) {
  const [a, b, c] = h.split(':').map(Number)
  return a * 3600 + b * 60 + (c || 0)
}

export function sToHms(s: number) {
  s = Math.max(0, Math.floor(s))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const x = s % 60
  return [h, m, x].map((v) => String(v).padStart(2, '0')).join(':')
}

/** Incident playing at reel time t (title cards belong to the incident they introduce). */
export function incidentAt(sc: Scenario, t: number): Incident | null {
  let best: Incident | null = null
  for (const inc of Object.values(sc.incidents).sort((a, b) => a.reel_start - b.reel_start)) {
    if (t >= inc.reel_start - inc.card_s) best = inc
  }
  return best
}

export function clockAt(sc: Scenario, t: number) {
  const inc = incidentAt(sc, t)
  if (!inc) return '--:--:--'
  const s = hmsToS(inc.clock_start) + Math.min(Math.max(t - inc.reel_start, -inc.card_s), inc.duration)
  return sToHms(s)
}

export function segmentAt(sc: Scenario, t: number) {
  return sc.segments.find((s) => t >= s.start && t < s.end) || sc.segments[sc.segments.length - 1]
}

export const sevRank = (a: Alert) => ({ critical: 3, high: 2, medium: 1, info: 0 })[a.severity]

export function ruleLabel(sc: Scenario, id: string) {
  const r = sc.procedures.find((p) => p.id === id)
  if (!r) return id
  return r.source === 'IOGP' ? `IOGP · ${r.iogp_rule}` : `${id} · ${r.title_he || r.title}`
}
