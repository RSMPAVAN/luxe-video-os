import { useEffect, useRef, useState } from 'react'
import { markPosted, pullBack, tryAgain } from '../api'
import { count, describe, isNews, percent, span, when, words } from '../format'
import { go, refreshAll, say, useNow, usePoll, useRoute, useWide } from '../hooks'
import { Icon } from '../icons'
import { Marker, STATE } from '../journey/Line'
import { Track } from '../journey/Track'
import { CameBack, Careful, Decisions, MadeView, stamp } from '../journey/Made'
import { Fold, Loading, Problem, Sample } from '../parts'
import { markOpened } from '../store'
import type { Film, Item, Journey, Stage } from '../types'
import { useDecide } from '../useDecide'
import { CommentPanel } from '../review/Comments'
import { Compare } from '../review/Compare'
import { Player, type PlayerHandle } from '../review/Player'
import { ScriptReader, useEdits } from '../review/Script'

export function FilmScreen({ id }: { id: string }) {
  const film = usePoll<Film>(`/films/${id}`)
  const journey = usePoll<Journey>(`/films/${id}/journey`)
  const error = film.error || journey.error
  if (!film.data || !journey.data) return <><Back /><h1>{error ? 'This did not open' : 'Opening'}</h1><Loading error={error} has={false} /></>
  // The key keeps typing and playback alive through polling, and starts clean on a new version.
  return <><Loading error={error} has /><JourneyPage key={film.data.item.since} film={film.data} journey={journey.data} /></>
}

const Back = ({ news = false }: { news?: boolean }) => <a className="back" href={news ? '#/news' : '#/tonight'}><Icon.back />{news ? 'News Desk' : 'Today'}</a>

function JourneyPage({ film, journey: j }: { film: Film; journey: Journey }) {
  const { item } = film
  const news = isNews(item)
  const wide = useWide()
  const [, , asked] = useRoute()
  const [first] = useState(j.here)                            // stays put while he reads, even when the film moves on
  const open = asked === 'none' && !wide ? '' : j.stages.some(s => s.id === asked) ? asked! : first
  const waiting = item.status === 'script_wait' || item.status === 'final_wait'
  const version = item.status === 'script_wait' ? film.script : item.status === 'final_wait' ? film.final : null
  const here = j.stages.findIndex(s => s.id === j.here)
  const atDecision = waiting && open === j.here
  const [all, setAll] = useState(false)
  const openAt = j.stages.findIndex(s => s.id === open)
  const folded = !wide && !all && here > 2 && (openAt === -1 || openAt >= here) ? here : 0       // on a phone the finished stages fold into one line
  const heading = useRef<HTMLHeadingElement>(null)
  const jump = useRef(false)
  const decide = useDecide(item, () => go(news ? 'news' : 'tonight'))
  const edits = useEdits(item, film.script, item.status === 'script_wait')
  const general = useRef<HTMLTextAreaElement>(null)
  const player = useRef<PlayerHandle>(null)
  useEffect(() => { if (atDecision && version) markOpened(item, version.id) }, [atDecision, version?.id]) // eslint-disable-line
  useEffect(() => { if (!jump.current) return
    jump.current = false
    if (wide) heading.current?.focus()
    else { const a = document.querySelector<HTMLElement>('.rail-stop > .is-open'); a?.focus(); a?.scrollIntoView?.({ block: 'start' }) }
   }, [open])

  const show = (id: string) => { jump.current = true; go(`film/${item.id}/${id}`) }
  const stage = j.stages.find(s => s.id === open)
  const panel = stage && (
    <section className="stage" aria-labelledby="stage-name" id="stage">
      <h2 id="stage-name" ref={heading} tabIndex={-1}>{stage.name}</h2>
      <p className="stage-state"><strong className={`word is-${stage.state}`}>{STATE[stage.state]}</strong>{stageTime(stage)}</p>
      <CameBack loops={stage.back} />
      {atDecision && version
        ? <Review film={film} decide={decide} edits={edits} general={general} player={player} />
        : <StageBody stage={stage} film={film} journey={j} show={show} />}
      <Workers stage={stage} />
    </section>
  )

  return (
    <div className="review">
      <Back news={news} />
      <header className="page-head review-head">
        <div>
          <h1>{item.title} <Sample on={item.sample} /></h1>
          <p className="lead">{describe(item)}{item.due ? `, planned for ${when(item.due)}` : ''}</p>
          {!atDecision && <p className={`now-line is-${j.stages[here]?.state}`} role="status"><strong>Stage {here + 1} of {j.stages.length}, {j.stages[here]?.name}.</strong> {j.sentence}</p>}
        </div>
        <div className="film-side"><Track journey={j} />
          {!news && <p className="film-links"><a href={`#/request/${item.id}`}>Change details</a>{film.final && <a href={`#/pack/${item.id}`}>Post pack</a>}</p>}</div>
      </header>

      <div className="journey">
        <nav aria-label="Stages of this film">
          <ol className="plain stages">
            {folded > 0 && <li className="rail-stop is-done"><button className="earlier" aria-expanded={false} onClick={() => setAll(true)}><Marker state="done" /><span className="rail-name">{folded} stages before this<span className="rail-state">Show them</span></span><span className="fold-mark"><Icon.back /></span></button></li>}
            {j.stages.slice(folded).map(s => {
              const on = s.id === open
              return (
                <li key={s.id} className={`rail-stop is-${s.state}${on && !wide ? ' has-panel' : ''}`}>
                  <a href={`#/film/${item.id}/${on && !wide ? 'none' : s.id}`} aria-current={s.id === j.here ? 'step' : undefined} aria-expanded={wide ? undefined : on} className={on ? 'is-open' : ''}
                    onClick={() => { jump.current = wide }}>
                    <Marker state={s.state} />
                    <span className="rail-name">{s.name}{on && wide && <span className="sr"> (shown beside)</span>}<span className="rail-state">{STATE[s.state]}{s.state === 'done' && s.ended ? `, ${stamp(s.ended)}` : ''}{s.back.length ? `. Came back ${s.back.length === 1 ? 'once' : `${s.back.length} times`}` : ''}</span></span>
                    <span className="fold-mark"><Icon.back /></span>
                  </a>
                  {on && !wide && panel}
                </li>
              )
            })}
          </ol>
        </nav>
        {wide && panel}
      </div>

      <div className="folds">
        <Cost film={film} />
        {film.events.length > 0 && <Fold title="Everything that happened" note={film.events.length === 1 ? '1 entry' : `${film.events.length} entries`}>
          <ul className="plain rows">{film.events.map((e, i) => <li key={i} className="pair"><span>{words(e.what)}</span><span className="muted">{when(e.at)}</span></li>)}</ul></Fold>}
      </div>

      {waiting && version && (atDecision
        ? <DecisionBar film={film} versionId={version.id} decide={decide} edits={edits} general={general} />
        : <div className="decision" role="group" aria-label="Your decision"><p>{item.kind === 'film' ? 'This film' : 'This item'} needs your decision.</p><button className="btn btn-gold" onClick={() => show(j.here)}>Go to it</button></div>)}
    </div>
  )
}

function stageTime(s: Stage): string {
  if (s.state === 'now' && s.started) return `, since ${stamp(s.started)}`
  if (s.state === 'done' && s.ended) return `, ${stamp(s.ended)}${s.started && s.ended - s.started >= 60 ? `. It took ${span(s.ended - s.started)}` : ''}`
  return ''
}

function StageBody({ stage: s, film, journey: j, show }: { stage: Stage; film: Film; journey: Journey; show: (id: string) => void }) {
  const names = (id: string | null) => j.stages.find(x => x.id === id)?.name ?? ''
  const made = Object.keys(s.made).length > 0
  const old = made && ['later', 'next', 'queued', 'now', 'blocked'].includes(s.state) && s.steps.some(x => x.round < Math.max(...j.stages.flatMap(y => y.steps.map(z => z.round)), 0))
  const last = s.id === 'yes_final' || s.id === 'ready' || s.id === 'posted' || s.id === 'designed'
  const notRun = ['later', 'next', 'queued'].includes(s.state)
  return (
    <>
      {s.from_other && <p className="muted">This part was made for the Telugu film. The English film uses it too.</p>}
      {s.id === j.here && film.item.trouble ? <Trouble item={film.item} /> : <>
        {s.id === j.here && ['blocked', 'ended'].includes(s.state) && <Problem>{j.sentence}</Problem>}
        {s.id === j.here && ['now', 'queued', 'next'].includes(s.state) && <p>{j.sentence}</p>}</>}
      {(notRun || s.state === 'blocked' || s.state === 'waiting') && <div className="will">
        <h3>What happens here</h3><p>{s.what}</p><p className="muted">Who does it: {s.who.join(', ')}</p></div>}
      {s.state === 'skipped' && <p>{j.stages.findIndex(x => x.id === s.id) > j.stages.findIndex(x => x.id === j.here) ? 'The film did not get this far.' : 'No work was done in this stage for this film.'}</p>}
      {s.state === 'done' && !made && !s.decisions.length && s.id !== 'posted' && <p>{s.id === 'idea' ? 'This item was started without a calendar entry.' : 'This stage is finished. It saved nothing that can be shown.'}</p>}
      <Decisions stage={s} loops={j.loops} names={names} />
      {s.id === 'yes_script' && film.script && <button className="btn" onClick={() => show('script')}>Read the script</button>}
      {old && <p className="muted">Below is what was made before. This stage runs again.</p>}
      {last && film.final && <Player item={film.item} version={film.final} marks={[]} title={film.item.title} />}
      {s.id === 'ready' && <Ready film={film} />}
      {s.id === 'posted' && s.state === 'done' && <p>{j.posted_at ? `You marked it as posted, ${stamp(j.posted_at)}.` : 'You marked it as posted.'}</p>}
      <MadeView stage={last ? { ...s, made: { ...s.made, files: undefined } } : s} film={film} />
      {s.id === 'yes_final' && <Older film={film} kind="final" />}
    </>
  )
}

/** What went wrong, what he can do, and the button when a new try can help. */
function Trouble({ item }: { item: Item }) {
  const t = item.trouble!
  const now = useNow()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run() {
    setBusy(true); setError('')
    try { await tryAgain(item.id); say('The crew tries again.'); refreshAll() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="box trouble" role="group" aria-label={t.stopped ? 'This film has stopped' : 'This film is waiting'}>
      <p className={t.stopped || t.told ? 'problem-text' : ''}>{t.reason}</p>
      {t.question && <p>{t.question}</p>}
      {!t.stopped && <p className="muted">{t.next_try_at && t.next_try_at > now + 30 ? `The studio tries again by itself, ${when(t.next_try_at)}.` : 'The studio tries again by itself soon.'}{t.told && t.waiting_since ? ` It has been waiting since ${when(t.waiting_since)}.` : ''}</p>}
      {t.can_try_again && <button className="btn btn-gold" disabled={busy} onClick={() => void run()}>{busy ? 'Starting' : 'Try again'}</button>}
      <Problem>{error}</Problem>
    </div>
  )
}

/** Post it by hand, or for news, pull it back. */
function Ready({ film: { item } }: { film: Film }) {
  if (item.status !== 'in_reserve' && item.status !== 'approved') return null
  return <><p>It is in the release folder{item.due ? `, planned for ${when(item.due)}` : ''}. Post it by hand, then tell the app.</p><PostButtons id={item.id} title={item.title} news={isNews(item)} /></>
}
export function PostButtons({ id, title, news }: { id: number; title: string; news: boolean }) {
  const [busy, setBusy] = useState(false)
  const [ask, setAsk] = useState(false)
  const [error, setError] = useState('')
  async function run(f: () => Promise<unknown>, done: string) {
    setBusy(true); setError('')
    try { await f(); say(done); refreshAll() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="post-buttons">
      {ask ? <div className="box" role="group" aria-label="Confirm pulling back">
        <p>Pull this back? It will not be posted. A copy stays in the release folder, so do not post that one.</p>
        <div className="btns"><button className="btn btn-red" disabled={busy} onClick={() => void run(() => pullBack(id), `“${title}” is pulled back.`)}>Yes, pull it back</button><button className="btn btn-quiet" autoFocus onClick={() => setAsk(false)}>Keep it</button></div>
      </div> : <div className="btns">
        <button className="btn btn-teal" disabled={busy} onClick={() => void run(() => markPosted(id), `“${title}” is marked as posted.`)}>I posted it</button>
        {news && <button className="btn" disabled={busy} onClick={() => setAsk(true)}>Pull it back</button>}</div>}
      <Problem>{error}</Problem>
    </div>
  )
}

/** Reading or watching before a decision. */
function Review({ film, decide, edits, general, player }: { film: Film; decide: ReturnType<typeof useDecide>; edits: ReturnType<typeof useEdits>; general: React.RefObject<HTMLTextAreaElement | null>; player: React.RefObject<PlayerHandle | null> }) {
  const { item } = film
  const script = item.status === 'script_wait'
  const version = (script ? film.script : film.final)!
  const older = film.versions.filter(v => v.kind === version.kind).sort((a, b) => b.number - a.number)
  const said = older[1] ? film.comments.filter(c => c.version_id === older[1]!.id) : []
  const changed = version.change_plan ? (
    <div className="changed"><h3>What changed in version {version.number}</h3><p>{version.change_plan}</p>
      {said.length > 0 && <ul>{said.map(c => <li key={c.id}>You said: {c.text}{c.change_made ? `. ${c.change_made}` : ''}</li>)}</ul>}</div>) : null
  return (
    <>
      <p>{isNews(item) ? 'This news item did not pass the news checks by itself, so it needs you.' : script ? 'Read the script. Nothing is filmed before you approve it.' : 'Watch the film. Nothing goes out before you approve it.'}</p>
      {item.careful && <Careful text={item.careful} />}
      {script ? <>{changed}<ScriptReader version={version} edits={edits} /><CommentPanel item={item} decide={decide} generalRef={general} timed={false} /></>
        : <div className={`final-cols final-${item.kind}`}>
          <Player ref={player} item={item} version={version} marks={decide.draft.saved} title={item.title} />
          <div className="beside">{changed}<CommentPanel item={item} decide={decide} generalRef={general} timed={!!item.video} player={player} /></div></div>}
      <Older film={film} kind={version.kind} />
    </>
  )
}

function Older({ film, kind }: { film: Film; kind: 'script' | 'final' }) {
  const all = film.versions.filter(v => v.kind === kind).sort((a, b) => b.number - a.number)
  return all.length > 1 ? <Fold title="Compare versions" note={`${all.length} versions`}><Compare versions={all} item={film.item} /></Fold> : null
}

function DecisionBar({ film, versionId, decide, edits, general }: { film: Film; versionId: number; decide: ReturnType<typeof useDecide>; edits: ReturnType<typeof useEdits>; general: React.RefObject<HTMLTextAreaElement | null> }) {
  const [ask, setAsk] = useState<'' | 'reject' | 'unsent'>('')
  const { error, busy } = decide
  const n = decide.comments.length
  const script = film.item.status === 'script_wait'
  function rework() {
    if (!n) { general.current?.focus(); general.current?.scrollIntoView?.({ block: 'center' }) }
    void decide.send('rework', versionId)
  }
  return (
    <div className="decision" role="group" aria-label="Your decision">
      <Problem>{error || edits.error}</Problem>
      {ask === 'reject' ? <>
        <p>Stop this film for good? It will not be made or posted. Its files are kept. To change something, send it back with comments.</p>
        <button className="btn btn-red" disabled={busy} onClick={() => void decide.send('reject', versionId)}>Yes, stop it</button>
        <button className="btn btn-quiet" autoFocus onClick={() => setAsk('')}>Keep it</button>
      </> : ask === 'unsent' && n > 0 ? <>
        <p>The crew has not seen your {count(n, 'comment')}. Approving leaves {n === 1 ? 'it' : 'them'} out.</p>
        <button className="btn btn-teal" disabled={busy} onClick={rework}>Send for rework</button>
        <button className="btn" disabled={busy} onClick={() => void decide.send('approve', versionId)}>Approve anyway</button>
        <button className="btn btn-quiet" onClick={() => setAsk('')}>Close</button>
      </> : edits.changed.length > 0 ? <>
        <p>You edited {count(edits.changed.length, 'line')}. Save first, then it is checked again.</p>
        <button className="btn btn-teal" disabled={edits.busy} onClick={() => void edits.save()}>Save my edits</button>
        <button className="btn btn-quiet" disabled={edits.busy} onClick={edits.undo}>Undo my edits</button>
      </> : <>
        <button className="btn btn-gold" disabled={busy} onClick={() => (n ? setAsk('unsent') : void decide.send('approve', versionId))}>Approve</button>
        <button className={`btn ${n ? 'btn-teal' : ''}`} disabled={busy} onClick={rework}>{n ? `Send back with ${count(n, 'comment')}` : script ? 'Send back with comments' : 'Send back with comments'}</button>
        <button className="btn btn-quiet" disabled={busy} onClick={() => setAsk('reject')}>Stop this film</button>
      </>}
    </div>
  )
}

const STEP = { queued: 'Not started', running: 'Working now', done: 'Done', failed: 'Failed' } as const
function Workers({ stage }: { stage: Stage }) {
  if (!stage.steps.length) return null
  const rounds = new Set(stage.steps.map(s => s.round)).size > 1
  return (
    <div className="workers"><h3>{stage.state === 'now' ? 'Who works here' : 'Who worked here'}</h3>
      <ul className="plain rows">{stage.steps.map(s => (
        <li key={s.round + s.name} className="pair">
          <span>{s.agent || 'The app'}, <span className="muted">{words(s.name).toLowerCase()}{rounds ? `, round ${s.round}` : ''}</span>{s.error && s.status !== 'done' && <span className="problem-text step-error">{s.error}</span>}</span>
          <span className={s.status === 'failed' ? 'problem-text' : s.status === 'running' ? 'good-text' : 'muted'}>{STEP[s.status]}{s.status === 'done' && s.started && s.ended ? ` in ${span(s.ended - s.started)}` : ''}</span>
        </li>))}</ul></div>
  )
}

function Cost({ film }: { film: Film }) {
  const { cost, usage: u } = film
  const money = cost > 0 ? `$${cost.toFixed(2)}` : 'Free so far'
  return (
    <Fold title="Cost and Claude use" note={u.five_hour !== null ? `${money}, ${percent(u.five_hour)} of a 5-hour limit` : money}>
      <ul className="plain rows">
        <li className="pair"><span>Money spent</span><span className="muted">${cost.toFixed(2)}</span></li>
        <li className="pair"><span>Part of the 5-hour Claude limit</span><span className="muted">{u.five_hour === null ? 'Not measured' : percent(u.five_hour)}</span></li>
        <li className="pair"><span>Part of the weekly Claude limit</span><span className="muted">{u.week === null ? 'Not measured' : percent(u.week)}</span></li>
        <li className="pair"><span>Claude tasks</span><span className="muted">{u.steps}</span></li>
      </ul>
    </Fold>
  )
}
