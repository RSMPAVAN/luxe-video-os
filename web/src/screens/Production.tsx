import { useState } from 'react'
import { count, isNews, shortDay } from '../format'
import type { Polled } from '../hooks'
import { phaseOf } from '../journey/Track'
import { Loading, Page, Preview, Sample } from '../parts'
import type { Home, Item } from '../types'
import { byDate } from './Tonight'

const COLUMNS = [['Plan and script', 'The agents research and write'], ['Your yes to the script', 'Nothing is made before this'], ['Making', 'Voices, pictures, movement, edit, checks'],
  ['Your yes to the film', 'Nothing goes out before this'], ['Ready to post', 'Waits for its day']] as const
const column = (i: Item) => i.status === 'script_wait' ? 1 : i.status === 'final_wait' ? 3 : ['in_reserve', 'approved'].includes(i.status) ? 4
  : i.status === 'producing' ? 2 : i.status === 'blocked' && phaseOf(i) >= 3 ? 2 : 0

/** Every film at the place where it is now, from left to right. */
export function Production({ home }: { home: Polled<Home> }) {
  const h = home.data
  const [show, setShow] = useState('')
  const all = h ? [...h.blocked, ...h.waiting, ...h.working, ...h.ready].filter(i => !isNews(i)) : []
  const shows = [...new Map(all.map(i => [i.show, i.show_name]))]
  const mine = all.filter(i => !show || i.show === show)
  return (
    <Page title="Production" lead={h ? `${count(mine.length, 'film')} between the first idea and the release.` : undefined}
      side={shows.length > 1 && <label className="filter">Show <select value={show} onChange={e => setShow(e.target.value)}><option value="">All shows</option>{shows.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>}>
      <Loading error={home.error} has={!!h} />
      {h && <div className="board">{COLUMNS.map(([name, what], n) => {
        const here = mine.filter(i => column(i) === n).sort(byDate)
        return (
          <section key={name} className={n === 1 || n === 3 ? 'is-yours' : ''} aria-label={name}>
            <header><h2>{name}</h2><span className="muted">{here.length}</span><p className="muted">{what}</p></header>
            {here.length ? <ul className="plain">{here.map(i => <Card key={i.id} item={i} />)}</ul> : <p className="quiet">Empty</p>}
          </section>
        )
      })}</div>}
    </Page>
  )
}

function Card({ item: i }: { item: Item }) {
  const stopped = i.status === 'blocked'
  const stage = i.journey?.stages.find(s => s.id === i.journey!.here)
  return (
    <li><a className={`card ${stopped ? 'is-stopped' : ''}`} href={`#/film/${i.id}`}>
      {i.cover && i.status !== 'script_wait' && <Preview item={i} />}
      <strong>{i.title}</strong><span className="muted">{i.show_name}{i.language === 'en' ? ', English' : ''} <Sample on={i.sample} /></span>
      {stopped ? <span className="problem-text">Stopped. {i.blocked_why}</span> : stage && ['now', 'queued'].includes(stage.state) && <span className="good-text">{stage.name}{i.steps_total > 0 && `, ${i.steps_done} of ${i.steps_total}`}</span>}
      {i.due && <span className="muted">Goes out {shortDay(i.due)}</span>}
    </a></li>
  )
}
