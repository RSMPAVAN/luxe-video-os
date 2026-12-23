import { usePoll } from '../hooks'
import { Loading, Page, Sample } from '../parts'
import type { Shows } from '../types'

const STATUS = { ready: 'Ready', setup_needed: 'Needs setup', planned: 'Planned', coming_soon: 'Coming soon' } as const
const MEANS = { ready: 'You can plan films for it in the calendar.', setup_needed: 'You must choose its look and voices first.', planned: 'It comes later in the build.', coming_soon: '' } as const

export function ShowsScreen() {
  const { data, error } = usePoll<Shows>('/shows', 15_000)
  return (
    <Page title="Shows" lead="Every show belongs to a format. A format must be ready before you can plan its films.">
      <Loading error={error} has={!!data} />
      {data && <ul className="plain formats">
        {data.packs.map(p => {
          const mine = data.shows.filter(s => s.format === p.id)
          return (
            <li key={p.id} className={p.status === 'coming_soon' ? 'is-soon' : ''}>
              <div><h2>{p.name}</h2>{p.length && <p className="muted">{p.length}</p>}</div>
              <div>{mine.length > 0 && <ul className="plain">{mine.map(s => <li key={s.id}>{s.name} <Sample on={s.sample} /></li>)}</ul>}
                {!mine.length && p.status !== 'coming_soon' && <p className="muted">No show yet</p>}</div>
              <div><p className={p.status === 'ready' ? 'good-text' : ''}>{STATUS[p.status] ?? p.status}</p>{MEANS[p.status] && <p className="muted">{MEANS[p.status]}</p>}</div>
            </li>
          )
        })}
      </ul>}
    </Page>
  )
}
