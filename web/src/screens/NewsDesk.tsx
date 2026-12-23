import { useState } from 'react'
import { count, isNews, span, when } from '../format'
import { useNow, usePoll } from '../hooks'
import { Empty, Fold, Loading, Page } from '../parts'
import { OnTheWay } from '../journey/Line'
import type { Home, News, Story } from '../types'
import { WaitingRow } from '../Waiting'
import { ReadyRow } from './Tonight'

const STATUS: Record<Story['status'], string> = { watching: 'Watching', verified: 'Verified', blocked: 'Blocked', waiting: 'Needs you', published: 'Published' }
const tone = (s: Story['status']) => (s === 'waiting' ? 'is-waiting' : s === 'blocked' ? 'is-problem' : s === 'watching' ? '' : 'is-good')

export function NewsDesk() {
  const { data, error } = usePoll<News>('/news', 6000)
  const home = usePoll<Home>('/home').data
  const now = useNow()
  const [pick, setPick] = useState<Story['id'] | null>(null)
  if (!data) return <Page title="News Desk"><Loading error={error} has={false} /></Page>
  const c = data.clock
  const story = data.stories.find(s => s.id === pick)
  const stuck = home?.waiting.filter(isNews) ?? [], ready = home?.ready.filter(isNews) ?? []
  const way = [...(home?.working ?? []), ...(home?.blocked ?? [])].filter(isNews)
  const broken = data.feeds.filter(f => f.works === false).length
  return (
    <Page title="News Desk" side={
      <div className="news-clock">
        <p><strong>Next bulletin {when(c.next)}</strong>{c.next > now ? `, in ${span(c.next - now)}` : ''}</p>
        <p className="muted">Its script is due at {when(c.script_by)}, its video at {when(c.final_by)}.</p>
      </div>}>
      <Loading error={error} has />
      <p className="lead desk-lead">News does not wait for your approval. It goes on when it passes the checks. You can pull anything back until it is posted.</p>
      {stuck.length > 0 && <section aria-labelledby="stuck"><h2 id="stuck">Did not pass the checks by itself</h2>
        <p className="muted">These wait for you. They are not posted unless you approve.</p>
        <ul className="plain waiting-list">{stuck.map(i => <WaitingRow key={`${i.id}:${i.since}`} item={i} />)}</ul></section>}
      <section className={stuck.length ? 'block' : ''} aria-labelledby="news-ready"><h2 id="news-ready">Ready to post</h2>
        {ready.length ? <ul className="plain rows">{ready.map(i => <ReadyRow key={i.id} item={i} />)}</ul> : <p className="muted">Nothing is ready yet.</p>}</section>
      {way.length > 0 && <section className="block" aria-labelledby="news-way"><h2 id="news-way">On the way</h2><OnTheWay items={way} /></section>}
      <section className="block" aria-labelledby="stories">
        <h2 id="stories">Stories</h2>
        <p className="muted">A story needs two independent sources, or one official source.</p>
        {data.stories.length === 0 ? <Empty title="No stories yet">The desk collects news through the day.</Empty> : (
          <ul className="plain stories">
            {data.stories.map(s => {
              const open = story?.id === s.id
              return (
                <li key={s.id}>
                  <button className="story" aria-expanded={open} onClick={() => setPick(open ? null : s.id)}>
                    <span className="story-title">{s.title}</span>
                    <span className="muted">{s.area.replace(/\b[a-z]/, x => x.toUpperCase())}</span>
                    <span className="muted">{count(s.sources.length, 'source')}{s.sources.some(x => x.official) ? ', 1 official'.replace('1', String(s.sources.filter(x => x.official).length)) : ''}</span>
                    <span className={`status ${tone(s.status)}`}>{STATUS[s.status] ?? s.status}</span>
                  </button>
                  {open && <div className="sources">{s.sources.map((x, i) => (
                    <article key={i}><h3>{x.outlet}</h3><p>{x.title}</p>
                      <p className="muted">{x.official ? 'Official source' : 'News outlet'}{x.at ? `, ${when(x.at)}` : ''}</p>
                      {/^https?:/i.test(x.link) && <a href={x.link} target="_blank" rel="noreferrer">Open the source</a>}</article>))}</div>}
                </li>
              )
            })}
          </ul>
        )}
      </section>
      {data.feeds.length > 0 && <Fold title="Where the news comes from" note={broken ? <span className="problem-text">{broken} of {data.feeds.length} do not work</span> : count(data.feeds.length, 'source')}>
        <ul className="plain rows">{data.feeds.map(f => (
          <li key={f.outlet + f.address} className="pair"><span>{f.outlet} <span className="muted">{f.group}</span>{f.note && <span className="muted step-error">{f.note}</span>}</span>
            <span className={f.works === false ? 'problem-text' : 'muted'}>{f.works === null ? 'Not tested' : f.works ? 'Works' : 'Does not work'}{f.checked ? `, checked ${when(f.checked)}` : ''}</span></li>))}</ul>
      </Fold>}
    </Page>
  )
}
