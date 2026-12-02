/**
 * Hebrew sentences with English quotes, tags and times inside: isolate every quoted span and every Latin run,
 * so the browser's bidi algorithm does not scramble the punctuation around them.
 */
const TOKEN = /("[^"]*")|(\([^()]*\))|([A-Za-z0-9][A-Za-z0-9 ,.;:'/#+\-]*[A-Za-z0-9%.])/g

export default function Bidi({ text }: { text: string }) {
  const out: React.ReactNode[] = []
  let last = 0
  let k = 0
  for (const m of text.matchAll(TOKEN)) {
    const i = m.index ?? 0
    if (i > last) out.push(text.slice(last, i))
    // parenthesised groups may hold Hebrew: let the browser pick their direction
    if (m[1]) out.push(<bdi key={k++} dir="ltr" className="quote">{m[0]}</bdi>)
    else out.push(m[2] ? <bdi key={k++}>{m[0]}</bdi> : <bdi key={k++} dir="ltr">{m[0]}</bdi>)
    last = i + m[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return <>{out}</>
}
