import { useState } from 'react'
import { count, day, isoDay, toDate } from '../../format'
import { usePoll } from '../../hooks'
import { Loading, Page, Panel, Problem, Tabs } from '../../parts'
import { Sure, useAct } from '../kit'
import './style.css'

interface Item { id: number | null; film_id: number; title: string; show_name: string; type: 'first' | 'again'; number: number; time: string; state: string; late: boolean; sentence: string; link: string }
interface Days { needs_you: number; days: { date: string; items: Item[] }[] }

export function Releases() {
  const [page, setPage] = useState(0)
  const start = new Date(); start.setDate(start.getDate() + page * 30)
  const end = new Date(start); end.setDate(end.getDate() + 29)
  const { data, error } = usePoll<Days>(`/releases?start=${isoDay(start)}&end=${isoDay(end)}`, 10_000)
  return (
    <Page title="Schedule" lead="Every film goes out again 10 days after you posted it, with a new hook, cover and text. News never does.">
      <Tabs label="Schedule" here="releases" tabs={[['calendar', 'Plan'], ['releases', 'Releases']]} />
      <div className="pager"><button className="btn btn-quiet" onClick={() => setPage(page - 1)}>Earlier</button><strong>{start.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })} to {end.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })}</strong><button className="btn btn-quiet" onClick={() => setPage(page + 1)}>Later</button></div>
      <Loading error={error} has={!!data} />
      {data && data.needs_you > 0 && <p className="note-box is-watch releases-need">{count(data.needs_you, 'release')} {data.needs_you === 1 ? 'needs' : 'need'} you. Nothing is posted by the app.</p>}
      {data && (data.days.some(d => d.items.length) ? <div className="stack-20">{data.days.filter(d => d.items.length).map(d => (
        <Panel key={d.date} title={title(d.date)} note={count(d.items.length, 'release')}><ul className="plain simple-list">{d.items.map((i, n) => <Row key={n} item={i} />)}</ul></Panel>))}</div>
        : <Panel title="No release in these days"><p className="quiet">When you mark a film as posted, its next date comes here by itself.</p></Panel>)}
    </Page>
  )
}
const title = (d: string) => { const s = day(toDate(d)!); return s.charAt(0).toUpperCase() + s.slice(1) }

function Row({ item: i }: { item: Item }) {
  const act = useAct()
  return (
    <li className={i.state === 'later' ? 'releases-later' : ''}>
      <div><h3><a href={i.link}>{i.title}</a></h3><p className="muted">{i.show_name}. {i.type === 'first' ? 'First release' : `Again, number ${i.number}`}{i.time ? `, ${i.time}` : ''}</p></div>
      <span className={i.state === 'ready' ? 'gold-text' : i.state === 'stopped' || i.late ? 'problem-text' : i.state === 'posted' ? 'good-text' : 'muted'}>{i.late && i.state !== 'posted' ? 'Late. ' : ''}{i.sentence}</span>
      {i.id !== null && ['ready', 'stopped', 'planned'].includes(i.state) && <div className="btns releases-btns">
        {i.state === 'ready' && <><a className="btn btn-small" href={`#/pack/${i.film_id}`}>Post pack</a><button className="btn btn-small btn-teal" disabled={act.busy} onClick={() => void act.run(`/releases/${i.id}`, { action: 'posted' }, 'Marked as posted. The next date is set.')}>I posted it</button></>}
        {i.state === 'stopped' ? <button className="btn btn-small" disabled={act.busy} onClick={() => void act.run(`/releases/${i.id}`, { action: 'again' })}>Check again</button>
          : <Sure label="Stop" question={`Stop releasing “${i.title}” again?`} yes="Yes, stop it" busy={act.busy} onYes={() => void act.run(`/releases/${i.id}`, { action: 'stop' }, 'This film does not go out again.')} />}</div>}
      <Problem>{act.error}</Problem>
    </li>
  )
}
