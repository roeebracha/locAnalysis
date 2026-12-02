import type { Report, Scenario } from './types'

// Server mode: the FastAPI app serves /api and /work. Static mode (no server): data/ and work/ next to index.html.
let mode: 'server' | 'static' = 'server'

export const media = (p?: string | null) => (p ? (mode === 'server' ? `/${p}` : `./${p}`) : '')
export const isStatic = () => mode === 'static'

export async function loadScenario(): Promise<Scenario> {
  try {
    const r = await fetch('/api/scenario')
    if (r.ok && (r.headers.get('content-type') || '').includes('json')) return await r.json()
  } catch {
    /* fall through to static */
  }
  mode = 'static'
  const r = await fetch('./data/scenario.json')
  if (!r.ok) throw new Error('scenario not found')
  return await r.json()
}

export async function health(): Promise<{ llm: boolean; model: string }> {
  if (mode === 'static') return { llm: false, model: '' }
  try {
    const r = await fetch('/api/health')
    return await r.json()
  } catch {
    return { llm: false, model: '' }
  }
}

export async function chatStream(
  messages: { role: string; content: string }[],
  uptoReelT: number | null,
  onChunk: (s: string) => void,
): Promise<string> {
  const r = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages, upto_reel_t: uptoReelT }),
  })
  const source = r.headers.get('X-Answer-Source') || ''
  const reader = r.body!.getReader()
  const dec = new TextDecoder()
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    onChunk(dec.decode(value, { stream: true }))
  }
  return source
}

export async function makeReport(useLlm: boolean): Promise<Report> {
  if (mode === 'static') {
    const r = await fetch('./data/report.json')
    return await r.json()
  }
  const r = await fetch('/api/report', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ use_llm: useLlm }),
  })
  return await r.json()
}
