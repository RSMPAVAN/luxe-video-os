import { useState } from 'react'
import { count, when, words } from '../format'
import { usePoll } from '../hooks'
import { Loading, Page, Tabs } from '../parts'
import { TABS } from '../wings/system'
import type { Agent, Crew } from '../types'

export function CrewScreen() {
  const { data, error } = usePoll<Crew>('/crew', 15_000)
  const [pick, setPick] = useState('')
  const rooms = data?.rooms ?? []
  const total = rooms.reduce((n, r) => n + r.agents.length, 0)
  return (
    <Page title="Control room" lead={data ? `${total} agents in ${count(rooms.length, 'room')}. Press a name to see what it does.` : undefined}>
      <Tabs label="Control room" here="crew" tabs={TABS} />
      <Loading error={error} has={!!data} />
      {rooms.map(r => {
        const open = r.agents.find(a => `${r.name}/${a.name}` === pick)
        return (
          <section key={r.name} className="room">
            <h2>{r.name}</h2>
            <div>
              <ul className="plain names">{r.agents.map(a => {
                const id = `${r.name}/${a.name}`
                return <li key={a.name}><button aria-expanded={pick === id} onClick={() => setPick(pick === id ? '' : id)}>{a.name}</button></li>
              })}</ul>
              {open && <Card agent={open} />}
            </div>
          </section>
        )
      })}
    </Page>
  )
}

const Card = ({ agent: a }: { agent: Agent }) => (
  <div className="agent">
    <h3>{a.name}</h3>
    <p>{a.job}</p>
    <dl>
      {a.delivers && <><dt>Delivers</dt><dd>{a.delivers}</dd></>}
      {a.never && <><dt>Never</dt><dd>{words(a.never)}</dd></>}
      {a.reviewed_by && <><dt>Checked by</dt><dd>{a.reviewed_by}</dd></>}
      <dt>Recent work</dt>
      <dd>{a.recent.length ? <ul className="plain">{a.recent.map((r, i) => <li key={i}><a href={`#/film/${r.film_id}`}>{r.title}</a> <span className="muted">{words(r.step)}, {when(r.at)}</span></li>)}</ul> : 'None yet'}</dd>
    </dl>
  </div>
)
