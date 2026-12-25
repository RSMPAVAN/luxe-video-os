import { count, span, when } from '../../format'
import { useNow, usePoll } from '../../hooks'
import { Loading, Page, Panel, Sample } from '../../parts'
import './style.css'

interface Waiting { film_id: number; kind: 'script' | 'final' | 'idea'; what: string; title: string; show_name: string; sample: boolean; why_it_waits: string; yes_starts: string; due: string | null; since: number; changed: string; look_first: string[]; blocked_by: string; link: string }
interface Other { wing: string; title: string; what: string; link: string; since: number; due?: string }

/** The one list of everything that waits for him, oldest date first, each with what his yes starts. */
export function Approvals() {
  const { data, error } = usePoll<{ films: Waiting[]; other: Other[] }>('/approvals', 5000)
  const now = useNow()
  const films = data?.films ?? [], other = data?.other ?? []
  const group = (title: string, items: Waiting[]) => items.length > 0 && <Panel title={title} note={items.length}><ul className="plain">{items.map(f => (
    <li key={f.film_id} className="approvals-item">
      <div><h3><a href={f.link}>{f.title}</a> <Sample on={f.sample} /></h3><p className="muted">{f.show_name}. {f.due ? `Goes out ${when(f.due)}. ` : ''}Waiting {span(now - f.since)}.</p>
        {f.changed && <p>Changed: {f.changed}</p>}{f.look_first.map(x => <p key={x} className="gold-text">{x}</p>)}{f.blocked_by && <p className="problem-text">{f.blocked_by}</p>}</div>
      <p className="approvals-starts"><span className="muted">Your yes starts</span>{f.yes_starts}</p>
      <a className="btn btn-gold" href={f.link}>{f.kind === 'final' ? 'Watch film' : 'Read script'}</a>
    </li>))}</ul></Panel>
  return (
    <Page title="Approvals" lead={data ? films.length + other.length ? `${count(films.length + other.length, 'thing')} ${films.length + other.length === 1 ? 'waits' : 'wait'} for you. Approve, send back with a comment, or edit it yourself.` : 'Nothing waits for you.' : undefined}>
      <Loading error={error} has={!!data} />
      <div className="stack-20">
        {group('Scripts to read', films.filter(f => f.kind !== 'final'))}{group('Films to watch', films.filter(f => f.kind === 'final'))}
        {other.length > 0 && <Panel title="Other things" note={other.length}><ul className="plain simple-list">{other.map((o, n) => <li key={n}><div><h3>{o.title}</h3><p className="muted">{o.what}{o.due ? ` ${when(o.due)}.` : ''}</p></div>{o.link && <a className="btn" href={o.link}>Open</a>}</li>)}</ul></Panel>}
        {data && !films.length && !other.length && <Panel title="You are done"><p className="quiet">New scripts and films come here by themselves. Until then nothing is filmed and nothing goes out.</p></Panel>}
      </div>
    </Page>
  )
}
