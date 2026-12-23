import { useState } from 'react'
import { count, span, when } from '../format'
import { useNow, usePoll } from '../hooks'
import { Empty, Fold, Loading, Page } from '../parts'
import type { News, Story } from '../types'
import { WaitingRow } from '../Waiting'

const STATUS: Record<Story['status'], string> = { watching: 'Watching', verified: 'Verified', blocked: 'Blocked', waiting: 'Waiting for you', published: 'Published' }
const tone = (s: Story['status']) => (s === 'waiting' ? 'is-waiting' : s === 'blocked' ? 'is-problem' : s === 'watching' ? '' : 'is-good')

export function NewsDesk() {
  const { data, error } = usePoll<News>('/news', 6000)
  const now = useNow()
  const [pick, setPick] = useState<Story['id'] | null>(null)
  if (!data) return <Page title="News Desk"><Loading error={error} has={false} /></Page>
  const c = data.clock
  const story = data.stories.find(s => s.id === pick)
  const drafts = data.drafts.filter(d => d.status.endsWith('_wait'))
  const broken = data.feeds.filter(f => f.works === false).length
  return (
    <Page title="News Desk" side={
      <div className="news-clock">
        <p><strong>Next bulletin {when(c.next)}</strong>{c.next > now ? `, in ${span(c.next - now)}` : ''}</p>
        <p className="muted">Approve the script by {when(c.script_by)} and the film by {when(c.final_by)}.</p>
      </div>}>
      <Loading error={error} has />
      {drafts.length > 0 && <section aria-labelledby="drafts"><h2 id="drafts">Waiting for you</h2>
        <ul className="plain waiting-list">{drafts.map((i, k) => <WaitingRow key={`${i.id}:${i.since}`} item={i} first={k === 0} />)}</ul></section>}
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
                    <span className="muted">{s.area}</span>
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
