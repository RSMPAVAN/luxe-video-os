import { useState } from 'react'
import { markPosted } from '../api'
import { count, describe, itemStatus, language, statusText, when, words } from '../format'
import { refreshAll, say, type Polled } from '../hooks'
import { Empty, Loading, Preview, Problem, Sample } from '../parts'
import type { Claude, Home, Item } from '../types'
import { WaitingRow } from '../Waiting'

export function Tonight({ home }: { home: Polled<Home> }) {
  const h = home.data
  if (!h) return <Loading error={home.error} has={false} />
  const n = h.waiting.length
  return (
    <>
      <Loading error={home.error} has />
      {h.claude.paused && <Paused claude={h.claude} />}
      <header className="page-head">
        <div>
          <h1>{n ? `${count(n, 'thing')} ${n === 1 ? 'is' : 'are'} waiting for you` : 'Nothing is waiting for you'}</h1>
          {h.next_bulletin && <p className="lead">Next bulletin: {when(h.next_bulletin.due)}. {h.next_bulletin.status.endsWith('_wait') ? 'It needs your approval.' : `${statusText(h.next_bulletin.status)}.`}</p>}
        </div>
      </header>
      <div className="tonight">
        <div>
          {n ? <ul className="plain waiting-list">{h.waiting.map((i, k) => <WaitingRow key={`${i.id}:${i.since}`} item={i} first={k === 0} />)}</ul>
            : <Empty title="You are done for tonight">The crew keeps working from the calendar. New scripts and films will appear here.</Empty>}
          {h.ready.length > 0 && (
            <section className="block" aria-labelledby="ready">
              <h2 id="ready">Ready to post</h2>
              <p className="muted">Approved and in the release folder. Post them by hand, then tell the app.</p>
              <ul className="plain rows">{h.ready.map(i => <Ready key={i.id} item={i} />)}</ul>
            </section>
          )}
        </div>
        <aside>
          <Reserve {...h.reserve} />
          {h.warnings.length > 0 && <section aria-label="Warnings"><ul className="plain warnings">{h.warnings.map(w => <li key={w}>{w}</li>)}</ul></section>}
          {h.blocked.length > 0 && (
            <section aria-labelledby="blocked">
              <h2 id="blocked">Blocked</h2>
              <ul className="plain rows">{h.blocked.map(i => <li key={i.id} className="stack"><a href={`#/film/${i.id}`}>{i.title}</a> <Sample on={i.sample} /><p className="problem-text">{i.blocked_why}</p></li>)}</ul>
            </section>
          )}
          <section aria-labelledby="working">
            <h2 id="working">The crew is working on</h2>
            {h.working.length ? <ul className="plain rows">{h.working.map(i => <Working key={i.id} item={i} paused={h.claude.paused} />)}</ul>
              : <p className="muted">Nothing right now. Add films in the <a href="#/calendar">calendar</a>.</p>}
          </section>
        </aside>
      </div>
    </>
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
    <section className="reserve" aria-labelledby="reserve">
      <h2 id="reserve">{ready} of {target} films in reserve</h2>
      <div className="pills" aria-hidden="true">{Array.from({ length: target }, (_, i) => <i key={i} className={i < ready ? 'full' : ''} />)}</div>
      <p className="muted">{typeof warning === 'string' && warning ? warning : ready >= target ? 'Daily posting can start.' : warning ? `The reserve is low. Daily posting starts at ${target}.` : `Daily posting starts at ${target}.`}</p>
    </section>
  )
}

function Working({ item: i, paused }: { item: Item; paused: boolean }) {
  return (
    <li className="stack">
      <a href={`#/film/${i.id}`}>{i.title}</a> <Sample on={i.sample} />
      <p className="muted">{i.step ? words(i.step) : itemStatus(i)}{i.steps_total > 0 ? `, ${i.steps_done} of ${i.steps_total} steps done` : ''}{paused && i.status === 'writing' ? '. Waits for Claude' : ''}</p>
      {i.steps_total > 0 && <span className="bar" aria-hidden="true"><i style={{ width: `${(i.steps_done / i.steps_total) * 100}%` }} /></span>}
    </li>
  )
}

function Ready({ item: i }: { item: Item }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function posted() {
    setBusy(true)
    try { await markPosted(i.id); say(`"${i.title}" is marked as posted.`); refreshAll() }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <li className="ready">
      <Preview item={i} />
      <div><a href={`#/film/${i.id}`}>{i.title}</a> <Sample on={i.sample} /><p className="muted">{i.due ? `Planned for ${when(i.due)}, in ${language(i.language)}` : describe(i)}</p><Problem>{error}</Problem></div>
      <button className="btn" disabled={busy} onClick={() => void posted()}>I posted it</button>
    </li>
  )
}
