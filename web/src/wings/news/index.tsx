import { useState } from 'react'
import { count, when } from '../../format'
import { usePoll } from '../../hooks'
import { Choice, Empty, Fold, Loading, Page, Panel, Problem, Tabs } from '../../parts'
import { Copy, Field, Now, Path, Sure, useAct, type PathStep } from '../kit'
import './style.css'

type Lang = 'te' | 'hi' | 'en'
interface Edition { text: string; '16:9'?: string; '9:16'?: string }
interface Check { check: string; ok: boolean; value: unknown }
interface Post { id: number; title: string; area: string; status: string; state: string; why: string; at: number; steps: PathStep[]; languages: Partial<Record<Lang, Edition>>; links: string[]; checks: Check[]; photo: { name: string; credit: string; page: string } | null; can_pull_back: boolean; needs_you: string; next: string; folder: string | null }
interface Bulletin { name: string; covers: string; id: number | null; version_id?: number; goes_out_at: number; list_closes: number; email_by: number; state: string; say: string; needs_you: string; next: string; how?: string; steps: PathStep[]; stories: { id: number; title: string; part: string; seconds: number }[]; candidates: { id: number; title: string }[]; video: Record<string, string> | null; checks: Check[]; last: { title: string; state: string; why: string; how: string } | null }
interface Story { id: number; title: string; area: string; status: string; updated: number; sources: { outlet: string; title: string; link: string; at: number; official: boolean }[] }
interface Feed { outlet: string; address: string; group: string; works: boolean | null; checked: number | null; note: string }
interface Desk { bulletin: Bulletin; posts: { today: Post[]; left_out: { id: number; title: string; state: string; why: string }[]; next_at: number; note: string }; channels: { id: string; name: string; connected: boolean; note: string }[]; stories: Story[]; feeds: Feed[] }

const TABS: [string, string][] = [['news', 'Picture posts'], ['news/bulletin', 'Bulletin'], ['news/stories', 'Stories'], ['news/sources', 'Sources']]
const LANGS: [Lang, string][] = [['te', 'Telugu'], ['hi', 'Hindi'], ['en', 'English']]
const STATE: Record<string, string> = { watching: 'Needs another source', verified: 'Confirmed', blocked: 'Not for us', waiting: 'Needs you', published: 'Used' }
const src = (path: string) => encodeURI(path)

export function NewsDesk({ id = '' }: { id?: string }) {
  const { data: d, error } = usePoll<Desk>('/news', 8000)
  const here = id ? `news/${id}` : 'news'
  return (
    <Page title="News Desk" lead="One picture post each hour in Telugu, Hindi and English, and a video bulletin at 9 in the morning and 9 at night.">
      <Tabs label="News Desk" here={here} tabs={TABS} /><Loading error={error} has={!!d} />
      {d && (id === 'bulletin' ? <BulletinRoom key={d.bulletin.id} b={d.bulletin} /> : id === 'stories' ? <Stories list={d.stories} /> : id === 'sources' ? <Sources feeds={d.feeds} channels={d.channels} /> : <Posts d={d} />)}
    </Page>
  )
}

function Posts({ d }: { d: Desk }) {
  const [pick, setPick] = useState(0)
  const p = d.posts.today.find(x => x.id === pick) ?? d.posts.today[0]
  return <>
    <p className="news-next">Next post {when(d.posts.next_at)}. {d.posts.note}</p>
    {p ? <div className="news-posts">
      <Panel title="Today" note={count(d.posts.today.length, 'post')}><ul className="plain news-list">{d.posts.today.map(x => { const small = x.languages.te?.['16:9']; return (
        <li key={x.id}><button aria-pressed={x.id === p.id} onClick={() => setPick(x.id)}>{small ? <img src={src(small)} alt="" loading="lazy" /> : <span className="news-none" />}<span><strong>{x.title}</strong><span className={x.needs_you ? 'gold-text' : x.status === 'blocked' ? 'problem-text' : 'muted'}>{x.state}</span></span></button></li>) })}</ul></Panel>
      <OnePost key={p.id} p={p} /></div>
      : <Panel title="Today"><Empty title="No post yet today">Each hour the most important new story becomes one post, if two sources confirm it.</Empty></Panel>}
    {d.posts.left_out.length > 0 && <div className="section-gap"><Panel title="Left out today" note={d.posts.left_out.length}><ul className="plain simple-list">{d.posts.left_out.map(x => <li key={x.id}><div>{x.title}<p className="muted">{x.why || x.state}</p></div></li>)}</ul></Panel></div>}
  </>
}

function OnePost({ p }: { p: Post }) {
  const act = useAct()
  const [lang, setLang] = useState<Lang>('te'), [shape, setShape] = useState<'16:9' | '9:16'>('16:9')
  const e = p.languages[lang], picture = e?.[shape]
  return (
    <Panel title={p.title}><div className="pad">
      <p className={p.why ? 'problem-text' : ''}>{p.why || `${p.state}. ${p.next}`}</p>
      {e ? <><div className="btns"><Choice label="Language" value={lang} options={LANGS.filter(([l]) => p.languages[l])} onChange={setLang} /><Choice label="Shape" value={shape} options={[['16:9', 'Wide'], ['9:16', 'Tall']]} onChange={setShape} /></div>
        <div className="news-one">{picture && <a href={src(picture)} target="_blank" rel="noreferrer"><img src={src(picture)} alt={`${p.title}, picture in ${LANGS.find(l => l[0] === lang)![1]}`} /></a>}
          <div><p className="news-text" lang={lang}>{e.text}</p><Copy text={e.text} name="post text" /></div></div></> : <p className="muted">The pictures are not made yet, or this post is from the old style.</p>}
      {p.photo && <p className="muted">Photo: {p.photo.credit}</p>}
      <div className="btns">{p.folder && <button className="btn" disabled={act.busy} onClick={() => void act.run(`/news/${p.id}/open`)}>Open the folder</button>}
        {p.status === 'in_reserve' && <Sure kind="btn" label="I posted it" question="Did you post it yourself on your channel? Then it is marked as posted." yes="Yes, it is out" onYes={() => void act.run(`/films/${p.id}/posted`, {}, 'Marked as posted.')} />}
        {p.can_pull_back && <Sure label="Pull it back" question="Pull this post back? It will not go out. The files are kept." yes="Yes, pull it back" onYes={() => void act.run(`/films/${p.id}/pull_back`, {}, 'It is pulled back.')} />}</div>
      <Problem>{act.error}</Problem></div>
      <Fold title="How it was made and checked"><Path steps={p.steps} /><ul className="plain">{p.checks.map(c => <li key={c.check} className={c.ok ? 'muted' : 'problem-text'}>{c.check}: {String(c.value)}</li>)}</ul><ul className="plain">{p.links.map(l => { const at = l.indexOf(': http'); return at > 0 ? <li key={l}><a href={l.slice(at + 2)} target="_blank" rel="noreferrer">{l.slice(0, at)}</a></li> : <li key={l}>{l}</li> })}</ul></Fold>
    </Panel>
  )
}

function BulletinRoom({ b }: { b: Bulletin }) {
  const act = useAct()
  const [words, setWords] = useState(''), [shape, setShape] = useState('16:9')
  const video = b.video?.[shape]
  const decide = (decision: string, said: string) => void act.run(`/films/${b.id}/decision`, { version_id: b.version_id, decision, ...(decision === 'rework' ? { comments: [{ t: null, text: words, changes_words: false }] } : { words }) }, said)
  return <>
    <Now sentence={b.say} need={b.needs_you} then={b.next} tone={['stopped', 'blocked'].includes(b.state) ? 'problem' : undefined} />
    <div className="two"><div className="stack-20">
      {video && <Panel title={b.name} note={<Choice label="Shape" value={shape} options={[['16:9', 'Wide'], ['9:16', 'Tall']]} onChange={setShape} />}><div className="pad"><video key={video} className={shape === '9:16' ? 'news-tall' : ''} controls playsInline src={src(video)} />
        {b.state === 'final_wait' && b.id && b.version_id && <><Field label="What should change?" wide><textarea rows={2} value={words} onChange={e => setWords(e.target.value)} /></Field><div className="btns"><button className="btn btn-gold" disabled={act.busy} onClick={() => decide('approve', 'Approved.')}>Approve</button><button className="btn" disabled={act.busy || !words.trim()} onClick={() => decide('rework', 'Your comment is sent. Now only your yes counts.')}>Send back with my comment</button><Sure label="Do not send it out" question="Stop this bulletin? It does not go out." yes="Stop it" onYes={() => decide('reject', 'The bulletin is stopped.')} /></div></>}<Problem>{act.error}</Problem></div></Panel>}
      <Panel title={b.stories.length ? 'Stories in this bulletin' : 'Good stories so far'} note={`From ${b.covers}`}>{(b.stories.length ? b.stories : b.candidates).length ? <ol className="plain simple-list">{(b.stories.length ? b.stories : b.candidates).map(s => <li key={s.id}><span>{s.title}</span></li>)}</ol> : <p className="quiet">None yet.</p>}</Panel>
      {b.last && <Panel title="The one before"><div className="pad"><p>{b.last.title}. {b.last.state}.</p><p className="muted">{b.last.how || b.last.why}</p></div></Panel>}
    </div><aside className="stack-20"><Panel title={`Way of the ${b.name.toLowerCase()}`}><Path steps={b.steps} /></Panel>
      <Panel title="Times"><dl className="news-times"><dt>List closes</dt><dd>{when(b.list_closes)}</dd><dt>Sent to you</dt><dd>{when(b.email_by)}</dd><dt>Goes out</dt><dd>{when(b.goes_out_at)}</dd></dl><p className="quiet">If you do not answer in time, it goes out only when the anchor and copyright checks passed.</p></Panel></aside></div>
  </>
}

function Stories({ list }: { list: Story[] }) {
  const [only, setOnly] = useState<'all' | 'verified' | 'watching'>('all')
  const shown = list.filter(s => only === 'all' || s.status === only)
  return <Panel title="Seen in the last 36 hours" note={<Choice label="Which stories" value={only} options={[['all', 'All'], ['verified', 'Confirmed'], ['watching', 'Waiting']]} onChange={setOnly} />}>
    <p className="quiet">A story needs two independent sources, or one official source.</p>
    {shown.length ? <div className="news-stories">{shown.map(s => <Fold key={s.id} title={s.title} note={<><span className="news-area">{s.area[0]?.toUpperCase() + s.area.slice(1)}</span><span>{count(s.sources.length, 'source')}</span><span className={s.status === 'verified' ? 'good-text' : ''}>{STATE[s.status] ?? s.status}</span></>}>
      <ul className="plain simple-list">{s.sources.map((x, i) => <li key={i}><div><strong>{x.outlet}</strong><p>{x.title}</p><p className="muted">{x.official ? 'Official source' : 'News outlet'}, {when(x.at)}</p></div>{/^https?:/i.test(x.link) && <a className="btn btn-small" href={x.link} target="_blank" rel="noreferrer">Open the source</a>}</li>)}</ul></Fold>)}</div> : <Empty title="No stories here">The desk collects news through the day.</Empty>}</Panel>
}

function Sources({ feeds, channels }: { feeds: Feed[]; channels: Desk['channels'] }) {
  const off = (f: Feed) => f.works === false && f.note.startsWith('Off'), broken = feeds.filter(f => f.works === false && !off(f)), good = feeds.filter(f => f.works), rest = feeds.filter(off)
  const rows = (list: Feed[]) => <ul className="plain simple-list">{list.map(f => <li key={f.outlet + f.address}><div>{f.outlet} <span className="muted">{f.group}</span>{f.note && <p className="muted">{f.note.replace(/^Off\. /, '')}</p>}</div><span className="muted">{f.checked ? `Checked ${when(f.checked)}` : 'Not tested'}</span></li>)}</ul>
  return <div className="stack-20">
    <Panel title="Where posts go"><ul className="plain simple-list">{channels.map(c => <li key={c.id}><div>{c.name}<p className="muted">{c.note}</p></div><span className={c.connected ? 'good-text' : 'gold-text'}>{c.connected ? 'Connected' : 'Not connected'}</span></li>)}</ul></Panel>
    {broken.length > 0 && <Panel title="Not working now" note={broken.length}>{rows(broken)}</Panel>}
    <Panel title="Working" note={good.length}>{rows(good)}</Panel>
    {rest.length > 0 && <Panel title="Not used, on purpose" note={rest.length}>{rows(rest)}</Panel>}</div>
}
