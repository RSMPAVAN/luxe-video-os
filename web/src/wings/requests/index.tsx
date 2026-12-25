import { useState } from 'react'
import { post } from '../../api'
import { when } from '../../format'
import { refreshAll, say, usePoll } from '../../hooks'
import { Icon } from '../../icons'
import { Fold, Loading, Page, Panel, Problem } from '../../parts'
import { Field } from '../kit'
import './style.css'

interface F { id: string; name: string; value: string | string[] | number | null; touches: string; help: string; list: boolean }
interface Details { what: string; film: { id: number; title: string; due: string }; can_change: boolean; why_not: string; fields: F[]; usual_length: string; shows: { id: string; name: string }[]; history: { at: number; restarted_from: string; changed: string[] }[] }
interface Checked { sentence: string; restarts_from: string; again: string[]; changed: { id: string; name: string }[] }
const text = (v: F['value']) => Array.isArray(v) ? v.join('\n') : String(v ?? '')

/** The details of one film. Before anything restarts he reads what will be made again. */
export function RequestDetails({ id = '' }: { id?: string }) {
  const { data: d, error } = usePoll<Details>(`/request/${id}`, 15_000)
  const [edit, setEdit] = useState<Record<string, string>>({})
  const [seen, setSeen] = useState<Checked | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const changed = d ? Object.fromEntries(Object.entries(edit).filter(([k, v]) => v !== text(d.fields.find(f => f.id === k)?.value ?? ''))) : {}
  async function send(save: boolean) {
    setBusy(true); setProblem('')
    try {
      const r = await post<Checked>(`/request/${id}${save ? '' : '/check'}`, { details: changed, ...(save && seen ? { confirm: seen.restarts_from } : {}) })
      if (save) { say('Saved. ' + r.sentence); setEdit({}); setSeen(null); refreshAll() } else setSeen(r)
    } catch (e) { setProblem((e as Error).message); setSeen(null) } finally { setBusy(false) }
  }
  const input = (f: F) => {
    const value = edit[f.id] ?? text(f.value), on = (v: string) => { setEdit(e => ({ ...e, [f.id]: v })); setSeen(null) }, off = !d!.can_change
    return f.id === 'show' ? <select value={value} disabled={off} onChange={e => on(e.target.value)}>{d!.shows.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
      : f.id === 'date' ? <input type="date" value={value.slice(0, 10)} disabled={off} onChange={e => on(e.target.value)} />
      : f.list || ['notes', 'picture_notes', 'topic'].includes(f.id) ? <textarea rows={3} value={value} disabled={off} onChange={e => on(e.target.value)} />
      : <input type="text" value={value} disabled={off} placeholder={f.id === 'length' ? d!.usual_length : ''} onChange={e => on(e.target.value)} />
  }
  const n = Object.keys(changed).length
  return (
    <><a className="page-back" href={`#/film/${id}`}><Icon.back />{d?.film.title ?? 'Film'}</a>
      <Page title="Change the details" lead="Only the work that your change touches is made again. Every version is kept.">
        <Loading error={error} has={!!d} />
        {d && <div className="two">
          <Panel title="Details">{!d.can_change && <p className="quiet">{d.why_not}</p>}<div className="form">{d.fields.map(f => <Field key={f.id} label={f.name} help={f.help} wide={f.list || ['notes', 'picture_notes', 'topic'].includes(f.id)}>{input(f)}</Field>)}</div></Panel>
          <aside className="stack-20">
            {d.can_change && <Panel title="What happens then"><div className="pad">
              {!n ? <p className="muted">Change something on the left. Before it is saved you read here what will be made again.</p> : seen ? <><p>{seen.sentence}</p>{seen.again.length > 0 && <ul>{seen.again.map(a => <li key={a}>{a}</li>)}</ul>}<button className="btn btn-teal" disabled={busy} onClick={() => void send(true)}>Save and go on</button></>
                : <button className="btn btn-teal" disabled={busy} onClick={() => void send(false)}>See what is made again</button>}
              {n > 0 && <button className="btn btn-quiet" onClick={() => { setEdit({}); setSeen(null) }}>Undo my changes</button>}<Problem>{problem}</Problem></div></Panel>}
            {d.history.length > 0 && <Fold title="Earlier changes" note={String(d.history.length)}><ul className="plain">{d.history.map(h => <li key={h.at} className="muted">{when(h.at)}: {h.changed.join(', ').replaceAll('_', ' ')}</li>)}</ul></Fold>}
          </aside></div>}
      </Page></>
  )
}
