import { useState } from 'react'
import { Fold } from '../../parts'

export interface Bar { label: string; value: number | null; text: string; more?: string }

/** One series over time. The name of a day shows under it, the exact number on hover, focus, and in the table. */
export function Columns({ title, bars, empty }: { title: string; bars: Bar[]; empty: string }) {
  const [at, setAt] = useState<number | null>(null)
  const top = Math.max(...bars.map(b => b.value ?? 0), 0)
  const shown = at === null ? null : bars[at]
  if (!bars.length || top === 0) return <p className="quiet">{empty}</p>
  return (
    <div className="columns">
      <p className="columns-now" aria-live="polite">{shown ? <><strong>{shown.text}</strong> {shown.label}{shown.more ? `, ${shown.more}` : ''}</> : <span className="muted">{title}. Point at a bar for its number.</span>}</p>
      <ul className="plain columns-plot" style={{ '--n': bars.length } as React.CSSProperties} onMouseLeave={() => setAt(null)}>
        {bars.map((b, i) => (
          <li key={b.label}><button type="button" aria-label={`${b.label}: ${b.text}${b.more ? `, ${b.more}` : ''}`} onMouseEnter={() => setAt(i)} onFocus={() => setAt(i)} onBlur={() => setAt(null)}>
            <span className="columns-space"><i style={{ height: `${((b.value ?? 0) / top) * 100}%` }} className={at === i ? 'is-on' : ''} /></span>
            <span className="columns-name">{bars.length > 10 && i % Math.ceil(bars.length / 7) ? '' : b.label}</span>
          </button></li>
        ))}
      </ul>
      <Fold title="As a table"><table className="table"><tbody>{bars.map(b => <tr key={b.label}><th scope="row">{b.label}</th><td>{b.text}</td><td className="muted">{b.more}</td></tr>)}</tbody></table></Fold>
    </div>
  )
}

/** Several names compared by one size, biggest first. */
export function Rows({ bars, empty }: { bars: Bar[]; empty: string }) {
  const top = Math.max(...bars.map(b => b.value ?? 0), 0)
  if (!bars.length) return <p className="quiet">{empty}</p>
  return (
    <ul className="plain bar-rows">{bars.map(b => (
      <li key={b.label} title={`${b.label}: ${b.text}`}><span>{b.label}</span><span className="bar-space" aria-hidden="true"><i style={{ width: top ? `${((b.value ?? 0) / top) * 100}%` : 0 }} /></span>
        <span className="bar-text">{b.text}{b.more && <span className="muted"> {b.more}</span>}</span></li>))}</ul>
  )
}
