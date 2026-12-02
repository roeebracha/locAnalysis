import { ChevronDown, Play } from 'lucide-react'
import { useState } from 'react'
import Bidi from './Bidi'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'
import { SEV_VAR } from '@/lib/scenario'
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

type Equipment = { tag: string; type: string; description: string; requires_permit: boolean }

function RuleRow({ r, sc, onSeek }: { r: RuleX; sc: Scenario; onSeek: (t: number) => void }) {
  const [open, setOpen] = useState(false)
  const hits = sc.alerts.filter((a) => a.rules.includes(r.id))
  const params = Object.entries(PARAM_HE).filter(([k]) => r[k as keyof RuleX] != null)
  const iogp = r.source === 'IOGP'
  return (
    <div className="rounded-lg border border-border bg-card/60">
      <div className="flex flex-wrap items-center gap-2 p-3">
        <button type="button" onClick={() => setOpen(!open)} className="flex min-w-0 flex-1 items-center gap-2 text-start" aria-expanded={open}>
          <ChevronDown className={cn('size-4 shrink-0 text-muted-foreground transition-transform', open && 'rotate-180')} />
          <span className="font-semibold">{r.title_he || r.title}</span>
          <Badge variant="outline" className={iogp ? 'text-[var(--sev-medium)]' : 'text-muted-foreground'}>
            {iogp ? 'IOGP' : 'כלל אתר'}
          </Badge>
          <span className="mono text-xs text-muted-foreground">{r.id}</span>
        </button>
        <div className="flex flex-wrap gap-1.5">
          {hits.length === 0 ? (
            <span className="text-xs text-muted-foreground">לא הופעל</span>
          ) : (
            hits.map((a) => (
              <Button key={a.id} variant="outline" size="xs" onClick={() => onSeek(Math.max(0, a.fire_reel_t - 4))} title={a.title_he}>
                <Play className="fill-current" style={{ color: SEV_VAR[a.severity] }} />
                <span className="mono">{a.clock}</span>
              </Button>
            ))
          )}
        </div>
      </div>
      {open && (
        <div className="flex flex-col gap-2 border-t border-border px-3 pt-2 pb-3 text-[13px] leading-relaxed">
          <p className="m-0">{r.engine_he}</p>
          {iogp ? (
            <div dir="ltr" className="rounded-md bg-[color-mix(in_oklch,var(--sev-medium)_8%,transparent)] px-3 py-2 text-start">
              <div className="font-semibold text-[var(--sev-medium)]">
                {r.iogp_rule} · <i>{r.iogp_statement}</i>
              </div>
              <ul className="mt-1 list-disc ps-5 text-muted-foreground">
                {(r.iogp_bullets || []).map((b, i) => (
                  <li key={i}>{b}</li>
                ))}
              </ul>
            </div>
          ) : (
            <div dir="ltr" className="rounded-md bg-muted/50 px-3 py-2 text-start text-muted-foreground">
              {r.title}: {r.text}
            </div>
          )}
          {(params.length > 0 || (r.inputs || []).length > 0) && (
            <div className="flex flex-wrap gap-1.5">
              {(r.inputs || []).map((x) => (
                <Badge key={x} variant="secondary">
                  {x}
                </Badge>
              ))}
              {params.map(([k, label]) => (
                <Badge key={k} variant="outline" className="text-muted-foreground">
                  {label}: <b className="mono text-foreground">{String(r[k as keyof RuleX])}</b>
                </Badge>
              ))}
            </div>
          )}
          {hits.map((a) => (
            <div key={a.id} className="text-muted-foreground">
              <span className="mono">{a.clock}</span> · <Bidi text={a.title_he} />
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function Procedures({ sc, onSeek }: { sc: Scenario; onSeek: (t: number) => void }) {
  const rules = sc.procedures as RuleX[]
  const iogp = rules.filter((r) => r.source === 'IOGP').length
  const equipment = (sc as unknown as { equipment?: Equipment[] }).equipment
  const [showEq, setShowEq] = useState(false)
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <Card className="gap-3 py-3">
        <CardHeader className="px-3">
          <CardTitle className="text-base">כללים</CardTitle>
          <p className="m-0 text-xs text-muted-foreground">
            {iogp} כללי <bdi>IOGP</bdi> · {rules.length - iogp} כללי אתר לדוגמה · בפיילוט: הנהלים של האתר
          </p>
        </CardHeader>
        <CardContent className="flex flex-col gap-2 px-3">
          {rules.map((r) => (
            <RuleRow key={r.id} r={r} sc={sc} onSeek={onSeek} />
          ))}
          <p dir="ltr" className="m-0 text-[11px] text-muted-foreground">
            IOGP Life-Saving Rules, Report 459 v3.0 (2018): titles, statements and bullets reproduced unamended.
          </p>
        </CardContent>
      </Card>

      <div className="flex flex-col gap-4">
        <Card className="gap-3 py-3">
          <CardHeader className="px-3">
            <CardTitle className="text-base">היתרי עבודה</CardTitle>
            <p className="m-0 text-xs text-muted-foreground">נתוני הדגמה · בפיילוט: ממערכת ההיתרים</p>
          </CardHeader>
          <CardContent className="px-3">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="text-start">היתר</TableHead>
                  <TableHead className="text-start">ציוד</TableHead>
                  <TableHead className="text-start">עבודה</TableHead>
                  <TableHead className="text-start">סטטוס</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sc.permits.map((p) => {
                  const last = p.status_history[p.status_history.length - 1]
                  const cond = p.conditions?.[0]
                  return (
                    <TableRow key={p.id}>
                      <TableCell className="mono">{p.id}</TableCell>
                      <TableCell className="mono">{p.equipment.join(', ')}</TableCell>
                      <TableCell dir="ltr" className="text-start whitespace-normal">
                        {p.work}
                        {cond && <div className="text-xs text-[var(--sev-medium)]">{cond.text}</div>}
                      </TableCell>
                      <TableCell>
                        <Badge variant={last?.status === 'ACTIVE' ? 'secondary' : 'outline'} className="mono">
                          {last?.status} {last?.at.slice(0, 5)}
                        </Badge>
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        {equipment && (
          <Card className="gap-3 py-3">
            <CardHeader className="px-3">
              <button type="button" onClick={() => setShowEq(!showEq)} className="flex items-center gap-2 text-start" aria-expanded={showEq}>
                <ChevronDown className={cn('size-4 text-muted-foreground transition-transform', showEq && 'rotate-180')} />
                <CardTitle className="text-base">מרשם ציוד</CardTitle>
                <span className="text-xs text-muted-foreground">
                  {equipment.filter((e) => e.requires_permit).length} מתוך {equipment.length} מחייבים היתר
                </span>
              </button>
            </CardHeader>
            {showEq && (
              <CardContent className="px-3">
                <Table>
                  <TableBody>
                    {equipment.map((e) => (
                      <TableRow key={e.tag}>
                        <TableCell className="mono">{e.tag}</TableCell>
                        <TableCell dir="ltr" className="text-start whitespace-normal text-muted-foreground">
                          {e.description}
                        </TableCell>
                        <TableCell>{e.requires_permit ? <Badge variant="outline">מחייב היתר</Badge> : null}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            )}
          </Card>
        )}
      </div>
    </div>
  )
}
