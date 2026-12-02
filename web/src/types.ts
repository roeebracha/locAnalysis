export type Role = 'control' | 'field'

export interface Statement {
  kind: string
  action?: string
  item?: string
  zone?: string | null
  place?: string
  people?: number
  state?: string
  words?: string
}

export interface Comms {
  order?: string
  readback?: 'ok' | 'missing' | 'none'
  readback_of?: string
  ok?: boolean
  late?: boolean
}

export interface Tx {
  id: string
  incident: string
  start: number
  end: number
  clock: string
  role: Role
  channel?: string
  speaker: string
  addressee?: string | null
  text: string
  confidence?: number | null
  normalized: string
  statements: Statement[]
  comms: Comms[]
}

export interface Segment {
  type: 'card' | 'clip'
  incident: string | null
  text?: string
  text_he?: string
  video?: string
  start: number
  end: number
}

export interface Incident {
  id: string
  zone: string
  title: string
  title_he?: string
  clock_start: string
  reel_start: number
  duration: number
  card_s: number
  zone_polygon?: number[][]
  frame?: number[]
  tracks_seen?: number
}

export interface Zone {
  kind: string
  label_he: string
  aliases?: string[]
  equipment?: string
  moving_equipment?: boolean
  min_people_when_running?: number
}

export interface VisionEvent {
  incident: string
  event: string
  track: number
  reel_t: number
  video_t: number
  clock: string
  zone: string
  thumb?: string | null
}

export interface Occupancy {
  incident: string
  zone: string
  reel_t0: number
  reel_t1: number
  people: number
}

export interface Check {
  text_he: string
  ok: boolean | null
  rule?: string | null
  detail?: string[] | null
  reel_t?: number | null
}

export interface RadioEvidence {
  tx: string
  reel_t: number
  end: number
  clock: string
  role: Role
  speaker: string
  quote: string
}

export interface VisionEvidence {
  incident: string
  reel_t0: number
  reel_t1: number
  thumb?: string | null
  track?: number
  event: string
}

export interface PermitEvidence {
  id: string
  work?: string
  type?: string
  status: string
  equipment?: string[]
}

export interface Alert {
  id: string
  incident: string
  type: 'comms' | 'permit' | 'zone'
  item?: string | null
  zone?: string | null
  title_he: string
  kind?: string
  severity: 'critical' | 'high' | 'medium' | 'info'
  status: 'open' | 'resolved' | 'handled'
  fire_reel_t: number
  resolved_reel_t?: number
  clock: string
  checks: Check[]
  rules: string[]
  rules_detail: { id: string; title?: string; title_he?: string; source: string }[]
  updates: { reel_t: number; clock: string; text_he: string }[]
  evidence: { radio: RadioEvidence[]; vision: VisionEvidence[]; permits: PermitEvidence[] }
}

export interface Rule {
  id: string
  source: string
  title?: string
  title_he?: string
  iogp_rule?: string
  iogp_statement?: string
  iogp_bullets?: string[]
  text: string
}

export interface Permit {
  id: string
  equipment: string[]
  work: string
  type: string
  responsible?: string
  status_history: { status: string; at: string; note?: string }[]
  isolations: { id: string; device: string; applied: string; removed: string | null }[]
  conditions?: { rule: string; min_people?: number; text: string }[]
}

export interface Kpis {
  radio_transmissions: number
  orders: number
  readback_ok_first_time: number
  camera_seconds: number
  people_tracked: number
  zone_entries: number
  alerts: number
  alerts_by_severity: Record<string, number>
  permit_checks: number
}

export interface Scenario {
  generated_at: string
  site: string
  camera: string
  credit: string
  date?: string
  asr: { engine: string; model?: string | null; language?: string; source: string }
  vision: { detector: string; tracker: string; zones: string; anonymization: string }
  media: { reel: string; radio: string; reel_clean?: string | null }
  wall?: { main_label_he?: string | null; cameras: { cam: string; label_he: string; video: string }[] }
  duration: number
  segments: Segment[]
  incidents: Record<string, Incident>
  zones: Record<string, Zone>
  transcript: Tx[]
  vision_events: VisionEvent[]
  occupancy: Occupancy[]
  alerts: Alert[]
  kpis: Kpis
  procedures: Rule[]
  permits: Permit[]
}

export interface Report {
  title_he: string
  audience_he: string
  site: string
  date?: string
  camera: string
  period: string
  generated_at: string
  sources_he: string[]
  summary_points: string[]
  narrative: string | null
  narrative_source?: string
  kpis: Kpis
  alerts: {
    id: string
    clock: string
    severity: string
    severity_he: string
    status: string
    status_he: string
    title_he: string
    incident: string
    findings: { ok: boolean | null; text_he: string; rule?: string | null }[]
    actions_taken: string[]
    radio: string[]
    video: { reel_t0: number; reel_t1: number; thumb?: string | null }[]
    rules: { id: string; name: string; source: string }[]
  }[]
  open_items: { alert: string; text_he: string }[]
  recommendations: { rule: string; text_he: string }[]
  limitations_he: string[]
  credit: string
}
