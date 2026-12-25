import { count, day, isNews, language, percent, shortDay, span, toDate, when } from '../format'
import { useNow, usePoll, type Polled } from '../hooks'
import { Track } from '../journey/Track'
import { Loading, Meter, Panel, Preview, Sample } from '../parts'
import type { Claude, Home, Item } from '../types'
import { WaitingRow } from '../Waiting'
import { PostButtons } from './Film'

const film = (i: Item) => !isNews(i)
export const byDate = (a: Item, b: Item) => String(a.due ?? '9').localeCompare(String(b.due ?? '9')) || a.id - b.id

export function Tonight({ home }: { home: Polled<Home> }) {
  const h = home.data
  const other = usePoll<{ other: { title: string; what: string; link: string }[] }>('/approvals', 8000).data?.other ?? []
  if (!h) return <><h1>Today</h1><Loading error={home.error} has={false} /></>
  const waiting = h.waiting.filter(film), working = h.working.filter(film).sort(byDate), stopped = h.blocked.filter(film)
  const running = working.filter(i => i.steps_total > 0), queue = working.length - running.length
  const today = new Date()
  return (
    <>
      <Loading error={home.error} has />
      {h.waiting.concat(h.working, h.ready).some(i => i.sample) && <p className="sample-note">You see sample content. Remove it in <a href="#/settings">Settings</a>.</p>}
      {h.claude.paused && <Paused claude={h.claude} />}
      <header className="page-head"><div>
        <h1>{waiting.length ? `${count(waiting.length, 'film')} ${waiting.length === 1 ? 'needs' : 'need'} your yes` : other.length ? `${count(other.length, 'thing')} ${other.length === 1 ? 'needs' : 'need'} your answer` : 'Nothing needs you now'}</h1>
        <p className="lead">{today.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}. {running.length ? `${count(running.length, 'film')} in work` : 'No film in work'}{stopped.length ? `, ${stopped.length} stopped` : ''}.</p>
      </div></header>
      <div className="desk">
        <div className="desk-main">
          <Panel title="Needs you" note={waiting.length + other.length || undefined}>
            {waiting.length ? <ul className="plain">{waiting.map(i => <WaitingRow key={`${i.id}:${i.since}`} item={i} />)}</ul>
              : !other.length && <p className="quiet">You are done. Scripts and films come here when they need your yes.</p>}
            {other.length > 0 && <ul className="plain simple-list">{other.slice(0, 4).map(o => <li key={o.title + o.link}><div><h3><a href={o.link}>{o.title}</a></h3><p className="muted">{o.what}</p></div><a className="btn btn-small" href={o.link}>Open</a></li>)}</ul>}
            {other.length > 4 && <p className="panel-foot"><a href="#/approvals">See all {other.length}</a></p>}
          </Panel>
          <Panel title="In work now" note={<a href="#/production">Open production</a>}>
            {running.length || stopped.length ? <ul className="plain">{[...stopped, ...running].map(i => <Work key={i.id} item={i} />)}</ul>
              : <p className="quiet">Nothing is being made. The next film starts from the <a href="#/calendar">schedule</a>.</p>}
            {queue > 0 && <p className="panel-foot">{count(queue, 'film')} approved or planned, waiting to start.</p>}
          </Panel>
          {h.ready.some(film) && <Panel title="Ready to post" note="You approved these. Nothing is posted by itself.">
            <ul className="plain">{h.ready.filter(film).sort(byDate).map(i => <ReadyRow key={i.id} item={i} />)}</ul></Panel>}
        </div>
        <aside className="desk-side" aria-label="Next and system">
          <Next home={h} />
          <System home={h} />
        </aside>
      </div>
    </>
  )
}

/** One film the system works on: who holds it now, and where it is on its way. */
function Work({ item: i }: { item: Item }) {
  const stopped = i.status === 'blocked'
  return (
    <li className="item work">
      <div className="item-text"><h3><a href={`#/film/${i.id}`}>{i.title}</a> <Sample on={i.sample} /></h3>
        <p className={stopped ? 'problem-text' : 'muted'}>{stopped ? `Stopped. ${i.blocked_why}` : i.journey?.sentence ?? i.show_name}</p></div>
      {i.journey && <Track journey={i.journey} />}
      <span className="item-due">{shortDay(i.due)}</span>
    </li>
  )
}

function Next({ home: h }: { home: Home }) {
  const all = [...h.ready, ...h.waiting, ...h.working].filter(i => i.due && (toDate(i.due)?.getTime() ?? 0) > Date.now() - 864e5).sort(byDate).slice(0, 7)
  let last = ''
  return (
    <Panel title="Goes out next" note={<a href="#/calendar">Schedule</a>}>
      {all.length ? <ol className="plain agenda">{all.map(i => {
        const d = day(toDate(i.due)!), head = d === last ? '' : d
        last = d
        const state = ['in_reserve', 'approved'].includes(i.status) ? 'Ready' : i.status.endsWith('_wait') ? 'Needs you' : 'In work'
        return <li key={i.id}><span className="agenda-day">{head}</span><a href={`#/film/${i.id}`}>{i.title}<span className="muted">{i.show_name}{i.language === 'en' ? ', English' : ''}</span></a>
          <span className={state === 'Ready' ? 'good-text' : state === 'Needs you' ? 'gold-text' : 'muted'}>{state}</span></li>
      })}</ol> : <p className="quiet">Nothing is planned yet.</p>}
    </Panel>
  )
}

function System({ home: h }: { home: Home }) {
  const now = useNow(), c = h.claude
  const left = (t: number | null) => (t && t > now ? `, new in ${span(t - now)}` : '')
  return (
    <Panel title="System" note={<a href="#/settings">Details</a>}>
      <div className="system">
        <Meter label="Claude, 5 hours" value={c.five} text={c.five === null ? 'Not measured' : `${percent(c.five)} used${left(c.five_resets)}`} />
        <Meter label="Claude, this week" value={c.week} text={c.week === null ? 'Not measured' : `${percent(c.week)} used`} />
        <Meter label="Films in reserve" value={h.reserve.ready / (h.reserve.target || 1)} text={`${h.reserve.ready} of ${h.reserve.target}`} />
        {h.next_bulletin && <p className="system-line"><span>Next bulletin</span><a href="#/news">{when(h.next_bulletin.due)}</a></p>}
        {h.warnings.length > 0 && <ul className="plain warnings" aria-label="Warnings">{h.warnings.map(w => <li key={w}>{w}</li>)}</ul>}
      </div>
    </Panel>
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

export function ReadyRow({ item: i }: { item: Item }) {
  return (
    <li className="item ready">
      <Preview item={i} />
      <div className="item-text"><h3><a href={`#/film/${i.id}`}>{i.title}</a> <Sample on={i.sample} /></h3>
        <p className="muted">{isNews(i) && <span className="good-text">Checked automatically</span>}{isNews(i) ? '. ' : ''}{i.show_name}, {language(i.language)}.{i.due ? ` Planned for ${when(i.due)}.` : ''}</p></div>
      <PostButtons id={i.id} title={i.title} news={isNews(i)} />
    </li>
  )
}
