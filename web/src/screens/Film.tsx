import { useEffect, useRef, useState } from 'react'
import { count, describe, isWaiting, percent, span, statusText, when, words } from '../format'
import { go, usePoll } from '../hooks'
import { Icon } from '../icons'
import { Empty, Fold, Loading, Problem, Sample, StatusText } from '../parts'
import { markOpened } from '../store'
import type { Film, Version } from '../types'
import { useDecide } from '../useDecide'
import { CommentPanel } from '../review/Comments'
import { Compare } from '../review/Compare'
import { Player, type PlayerHandle } from '../review/Player'
import { ScriptReader, useEdits } from '../review/Script'

export function FilmScreen({ id }: { id: string }) {
  const { data: film, error } = usePoll<Film>(`/films/${id}`)
  if (!film) return <><Back /><Loading error={error} has={false} /></>
  // The key keeps typing and playback alive through polling, and starts clean on a new version.
  return <><Loading error={error} has /><Review key={film.item.since} film={film} /></>
}

const Back = () => <a className="back" href="#/tonight"><Icon.back />Tonight</a>

function Review({ film }: { film: Film }) {
  const { item, script, final } = film
  const scriptStage = item.status === 'script_wait'
  const waiting = item.status === 'script_wait' || item.status === 'final_wait'
  const version = scriptStage ? script : item.status === 'final_wait' ? final : final ?? script
  const player = useRef<PlayerHandle>(null)
  const decide = useDecide(item, () => go('tonight'))
  const edits = useEdits(item, script, scriptStage)
  const [ask, setAsk] = useState<'' | 'reject' | 'unsent'>('')
  const general = useRef<HTMLTextAreaElement>(null)
  useEffect(() => { if (waiting && version) markOpened(item, version.id) }, [waiting, version?.id]) // eslint-disable-line

  const n = decide.comments.length
  const { error, busy } = decide
  function rework() {
    if (!version) return
    if (!n) { general.current?.focus(); general.current?.scrollIntoView?.({ block: 'center' }) }
    void decide.send('rework', version.id)
  }
  function approve() {
    if (!version) return
    if (n) return setAsk('unsent')
    void decide.send('approve', version.id)
  }

  const older = film.versions.filter(v => v.kind === (version?.kind ?? 'final')).sort((a, b) => b.number - a.number)
  const lastComments = older[1] ? film.comments.filter(c => c.version_id === older[1]!.id) : []

  const changed = version?.change_plan ? (
        <section className="changed"><h2>What changed in version {version.number}</h2><p>{version.change_plan}</p>
          {lastComments.length > 0 && <ul>{lastComments.map(c => <li key={c.id}>You said: {c.text}{c.change_made ? `. ${c.change_made}` : ''}</li>)}</ul>}
        </section>
  ) : null

  return (
    <div className="review">
      <Back />
      <header className="page-head review-head">
        <div>
          <h1>{item.title} <Sample on={item.sample} /></h1>
          <p className="lead">{describe(item)}{version && version.number > 1 ? `, version ${version.number}` : ''}. <StatusText status={item.status} text={waiting ? 'Waiting for you' : undefined} />{item.due ? `. Planned for ${when(item.due)}` : ''}</p>
        </div>
      </header>
      {item.careful && <p className="careful careful-big"><strong>Read carefully.</strong> {item.careful}</p>}
      {item.status === 'blocked' && <Problem>{item.blocked_why || 'This item is blocked.'}</Problem>}
      {version?.kind === 'script' && changed}

      {!version && <Empty title={statusText(item.status)}>There is nothing to look at yet. {item.steps_total > 0 ? `${item.steps_done} of ${item.steps_total} steps are done.` : ''}</Empty>}
      {version?.kind === 'script' && (
        <div className={waiting ? 'script-cols' : ''}>
          <ScriptReader version={version} edits={edits} />
          {waiting && <CommentPanel item={item} decide={decide} generalRef={general} timed={false} />}
        </div>
      )}
      {version?.kind === 'final' && (
        <div className={`final-cols final-${item.kind}`}>
          <Player ref={player} item={item} version={version} marks={decide.draft.saved} title={item.title} />
          {(waiting || changed) && <div className="beside">{changed}{waiting && <CommentPanel item={item} decide={decide} generalRef={general} timed={!!item.video} player={player} />}</div>}
        </div>
      )}

      <div className="folds">
        {version?.kind === 'final' && script && <Fold title="Script" note={`Version ${script.number}`}><ScriptReader version={script} /></Fold>}
        {version && version.checks.length > 0 && <Checks v={version} />}
        {older.length > 1 && <Fold title="Versions" note={`${older.length} versions, compare side by side`}><Compare versions={older} item={item} /></Fold>}
        <Cost film={film} />
        {film.steps.length > 0 && <Steps film={film} />}
        {film.events.length > 0 && <Fold title="History" note={count(film.events.length, 'entry').replace('entrys', 'entries')}>
          <ul className="plain rows">{film.events.map((e, i) => <li key={i} className="pair"><span>{words(e.what)}</span><span className="muted">{when(e.at)}</span></li>)}</ul></Fold>}
      </div>

      {waiting && version && (
        <div className="decision" role="group" aria-label="Your decision">
          <Problem>{error || edits.error}</Problem>
          {ask === 'reject' ? <>
            <p>Reject this for good? It will not be made or posted. Its files are kept.</p>
            <button className="btn btn-red" disabled={busy} onClick={() => void decide.send('reject', version.id)}>Yes, reject it</button>
            <button className="btn btn-quiet" autoFocus onClick={() => setAsk('')}>Keep it</button>
          </> : ask === 'unsent' && n > 0 ? <>
            <p>The crew has not seen your {count(n, 'comment')}. Approving leaves {n === 1 ? 'it' : 'them'} out.</p>
            <button className="btn btn-teal" disabled={busy} onClick={rework}>Send for rework</button>
            <button className="btn" disabled={busy} onClick={() => void decide.send('approve', version.id)}>Approve anyway</button>
            <button className="btn btn-quiet" onClick={() => setAsk('')}>Close</button>
          </> : edits.changed.length > 0 ? <>
            <p>You edited {count(edits.changed.length, 'line')}. Save first, then it is checked again.</p>
            <button className="btn btn-teal" disabled={edits.busy} onClick={() => void edits.save()}>Save my edits</button>
            <button className="btn btn-quiet" disabled={edits.busy} onClick={edits.undo}>Undo my edits</button>
          </> : <>
            <button className="btn btn-gold" disabled={busy} onClick={approve}>Approve</button>
            <button className={`btn ${n ? 'btn-teal' : ''}`} disabled={busy} onClick={rework}>{n ? `Send back with ${count(n, 'comment')}` : scriptStage ? 'Send back with comments' : 'Rework with my comments'}</button>
            <button className="btn btn-quiet" disabled={busy} onClick={() => setAsk('reject')}>Reject</button>
          </>}
        </div>
      )}
      {!waiting && isWaiting(item.status) && <p className="muted">Ideas are not decided on this screen yet.</p>}
    </div>
  )
}

function Checks({ v }: { v: Version }) {
  const bad = v.checks.filter(c => !c.ok).length
  return (
    <Fold title="Checks" note={bad ? <span className="problem-text">{bad} of {v.checks.length} failed</span> : `All ${v.checks.length} passed`} open={bad > 0}>
      <ul className="plain rows">{v.checks.map(c => <li key={c.check} className="pair"><span>{words(c.check)}</span><span className={c.ok ? 'muted' : 'problem-text'}>{c.ok ? 'Passed' : 'Failed'}{c.value !== null && c.value !== '' ? `, ${c.value}` : ''}</span></li>)}</ul>
    </Fold>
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

const STEP = { queued: 'Not started', running: 'Working now', done: 'Done', failed: 'Failed' } as const
function Steps({ film }: { film: Film }) {
  const last = Math.max(...film.steps.map(s => s.round))
  const now = film.steps.filter(s => s.round === last)
  const before = film.steps.filter(s => s.round !== last)
  const row = (s: Film['steps'][number]) => (
    <li key={s.round + s.name} className="pair">
      <span>{words(s.name)}{s.agent && <span className="muted"> by {s.agent}</span>}{s.error && s.status !== 'done' && <span className="problem-text step-error">{s.error}</span>}</span>
      <span className={s.status === 'failed' ? 'problem-text' : s.status === 'running' ? 'good-text' : 'muted'}>{STEP[s.status]}{s.status === 'done' && s.started && s.ended ? ` in ${span(s.ended - s.started)}` : ''}</span>
    </li>
  )
  return (
    <Fold title="How it was made" note={`${now.filter(s => s.status === 'done').length} of ${now.length} steps done`}>
      <ul className="plain rows">{now.map(row)}</ul>
      {before.length > 0 && <><h3>Earlier rounds</h3><ul className="plain rows">{before.map(row)}</ul></>}
    </Fold>
  )
}
