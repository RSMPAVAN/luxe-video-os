import { count, describe, isNews, language, when } from '../format'
import type { Polled } from '../hooks'
import { OnTheWay } from '../journey/Line'
import { Empty, Loading, Preview, Sample } from '../parts'
import type { Claude, Home, Item } from '../types'
import { WaitingRow } from '../Waiting'
import { PostButtons } from './Film'

const film = (i: Item) => !isNews(i)
const byDate = (a: Item, b: Item) => String(a.due ?? '9').localeCompare(String(b.due ?? '9')) || a.id - b.id

export function Tonight({ home }: { home: Polled<Home> }) {
  const h = home.data
  if (!h) return <><h1>Tonight</h1><Loading error={home.error} has={false} /></>
  const waiting = h.waiting.filter(film), ready = h.ready.filter(film)
  const way = [...waiting, ...h.working.filter(film), ...h.blocked.filter(film)].sort(byDate)
  const n = waiting.length
  return (
    <>
      <Loading error={home.error} has />
      {h.claude.paused && <Paused claude={h.claude} />}
      <header className="page-head"><div>
        <h1>{n ? `${count(n, 'film')} ${n === 1 ? 'needs' : 'need'} your yes` : 'Nothing needs you now'}</h1>
        <News home={h} />
      </div></header>
      <div className="tonight">
        <section aria-labelledby="needs">
          <h2 id="needs" className="sr">Needs you</h2>
          {n ? <ul className="plain waiting-list">{waiting.map((i, k) => <WaitingRow key={`${i.id}:${i.since}`} item={i} first={k === 0} />)}</ul>
            : <Empty title="You are done for tonight">The crew keeps working from the calendar. Scripts and films come here when they need your yes.</Empty>}
        </section>
        <aside aria-label="Reserve and warnings">
          <Reserve {...h.reserve} />
          {h.warnings.length > 0 && <ul className="plain warnings" aria-label="Warnings">{h.warnings.map(w => <li key={w}>{w}</li>)}</ul>}
        </aside>
      </div>
      <section className="block" aria-labelledby="way">
        <h2 id="way">On the way</h2>
        {way.length ? <><p className="muted">Every film goes through the same stages, from left to right.</p><OnTheWay items={way} /></>
          : <p className="muted">No film is being made. Add films in the <a href="#/calendar">calendar</a>.</p>}
      </section>
      {ready.length > 0 && (
        <section className="block" aria-labelledby="ready">
          <h2 id="ready">Ready to post</h2>
          <p className="muted">You approved these. They are in the release folder. Post them by hand, then tell the app.</p>
          <ul className="plain rows">{ready.map(i => <ReadyRow key={i.id} item={i} />)}</ul>
        </section>
      )}
    </>
  )
}

function News({ home }: { home: Home }) {
  const ready = home.ready.filter(isNews).length, stuck = home.waiting.filter(isNews).length + home.blocked.filter(isNews).length
  const next = home.next_bulletin ? `Next bulletin: ${when(home.next_bulletin.due)}. ` : ''
  return (
    <p className="lead">News runs by itself. {next}{ready > 0 && `${count(ready, 'news item')} ready to post. `}
      {stuck > 0 && `${count(stuck, 'news item')} did not pass the checks. `}<a href="#/news">Open the News Desk</a></p>
  )
}

function Paused({ claude }: { claude: Claude }) {
  const which = claude.kind === 'seven_day' ? 'the weekly limit' : claude.kind === 'five_hour' ? 'the 5-hour limit' : ''
  return (
    <section className="paused" aria-label="Claude limit">
      <h2>Claude limit reached{claude.continues_at ? `, continues at ${when(claude.continues_at)}` : ''}</h2>
      <p>{which ? `This is ${which}. ` : ''}{claude.resets_at ? '' : 'No reset time was given, so the app tries again every 30 minutes. '}Writing and checking wait. Rendering, voices and news collecting go on. You can still approve.</p>
    </section>
  )
}

/** Seven films in reserve, drawn as the pill inside the U of the logo. */
function Reserve({ ready, target, warning }: Home['reserve']) {
  return (
    <div className="reserve">
      <h2>{ready} of {target} films in reserve</h2>
      <div className="pills" aria-hidden="true">{Array.from({ length: target }, (_, i) => <i key={i} className={i < ready ? 'full' : ''} />)}</div>
      <p className="muted">{typeof warning === 'string' && warning ? warning : ready >= target ? 'Daily posting can start.' : warning ? `The reserve is low. Daily posting starts at ${target}.` : `Daily posting starts at ${target}.`}</p>
    </div>
  )
}

export function ReadyRow({ item: i }: { item: Item }) {
  return (
    <li className="ready">
      <Preview item={i} />
      <div><h3><a href={`#/film/${i.id}`}>{i.title}</a> <Sample on={i.sample} /></h3>
        {isNews(i) && <p className="good-text">Checked automatically</p>}
        <p className="muted">{i.due ? `Planned for ${when(i.due)}, in ${language(i.language)}` : describe(i)}</p></div>
      <PostButtons id={i.id} title={i.title} news={isNews(i)} />
    </li>
  )
}
