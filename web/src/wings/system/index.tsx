import { useState, type ReactNode } from 'react'
import { post } from '../../api'
import { count, span, when } from '../../format'
import { refreshAll, say, useNow, usePoll } from '../../hooks'
import { Loading, Meter, Page, Panel, Problem, Tabs } from '../../parts'
import { Columns, Rows } from './Bars'
import type { System } from './types'
import './style.css'

export const TABS: [string, string][] = [['system', 'Overview'], ['system/gpu', 'Graphics cards'], ['system/cost', 'Cost'], ['system/quality', 'Quality'], ['system/faults', 'Speed and faults'], ['crew', 'Agents']]
const usd = (n: number | null | undefined) => (n == null ? 'Not known' : n > 0 && n < 0.01 ? 'less than $0.01' : `$${n.toFixed(2)}`)
const tokens = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)} million tokens` : n >= 1000 ? `${Math.round(n / 1000)} thousand tokens` : `${n} tokens`)
const secs = (s: number | null) => (s == null ? 'Not known' : s < 1 ? `${Math.round(s * 1000)} ms` : s < 90 ? `${s.toFixed(1)} s` : span(s))
const dayShort = (d: string) => { const [, m, x] = d.split('-'); return `${Number(x)}/${Number(m)}` }

/** Everything about the health of the studio on one page: is it working, what does it cost, is the work good. */
export function ControlRoom({ id = '' }: { id?: string }) {
  const [days, setDays] = useState(7)
  const { data: s, error } = usePoll<System>(`/system?days=${days}`, 10_000)
  const tab = id ? `system/${id}` : 'system'
  return (
    <Page title="Control room" lead={s?.sentence} side={<label className="filter">Show the last <select value={days} onChange={e => setDays(Number(e.target.value))}><option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option></select></label>}>
      <Tabs label="Control room" here={tab} tabs={TABS} />
      <Loading error={error} has={!!s} />
      {s && (id === 'gpu' ? <Cards s={s} /> : id === 'cost' ? <Cost s={s} /> : id === 'quality' ? <Quality s={s} /> : id === 'faults' ? <Faults s={s} /> : <Overview s={s} />)}
    </Page>
  )
}

function Overview({ s }: { s: System }) {
  const now = useNow()
  const q = s.queue
  return (
    <div className="system-grid">
      <Panel title="Needs attention" note={s.alerts.length || undefined} className="is-wide">
        {s.alerts.length ? <ul className="plain">{s.alerts.map(a => <li key={a.id} className="alert"><span className={a.level === 'problem' ? 'problem-text' : 'gold-text'}>{a.level === 'problem' ? 'Problem' : 'Watch'}</span>
          <div><strong>{a.what}</strong><p className="muted">{a.do}</p></div><span className="muted">for {span(now - a.since)}</span></li>)}</ul> : <p className="quiet">Nothing. All rules are inside their limits.</p>}
      </Panel>
      <Panel title="Jobs that run by themselves">
        <ul className="plain">{s.jobs.map(j => <li key={j.name} className="job"><span className={`dot ${j.ok === false ? 'is-bad' : j.ok ? 'is-good' : ''}`} aria-hidden="true" />
          <div>{j.name}{j.note && <p className="muted">{j.note}</p>}</div><span className={j.ok === false ? 'problem-text' : 'muted'}>{j.ok === false ? 'Failed' : j.last ? `${span(now - j.last)} ago` : 'Not run yet'}</span></li>)}</ul>
      </Panel>
      <div className="system-stack">
        <Panel title="Queue"><dl className="numbers">{([['Agents', q.agent], ['Rendering', q.work], ['Waiting for you', q.waiting], ['Failed', q.failed]] as const).map(([n, v]) => <div key={n}><dt>{n}</dt><dd className={n === 'Failed' && v ? 'problem-text' : ''}>{v}</dd></div>)}</dl></Panel>
        <Panel title="This Mac"><ul className="plain">{s.health.map(c => <li key={c.name} className="job"><span className={`dot ${c.ok === false ? 'is-bad' : c.ok ? 'is-good' : ''}`} aria-hidden="true" /><div>{c.name}{c.help && <p className="muted">{c.help}</p>}</div><span className={c.ok === false ? 'problem-text' : 'muted'}>{c.value}</span></li>)}
          <li className="job"><span className={`dot ${s.backup.last ? 'is-good' : 'is-bad'}`} aria-hidden="true" /><div>Backup<p className="muted">{s.backup.restore_tested ? `Restore tested ${when(s.backup.restore_tested)}` : 'Restore not tested yet'}</p></div><span className="muted">{s.backup.last ? when(s.backup.last) : 'None yet'}</span></li></ul></Panel>
      </div>
    </div>
  )
}

/** What makes the pictures move: the card in this Mac, and the one rented on Colab. */
function Cards({ s }: { s: System }) {
  const now = useNow(), { mac: m, colab: c } = s.gpu, bad = c.state === 'lost' || c.state === 'check'
  return (
    <div className="system-grid">
      <Panel title="In this Mac" note={m.name}><div className="system">
        <Meter label="Graphics card" value={(m.busy ?? 0) / 100} text={m.busy === null ? 'Not known' : `${m.busy}% busy`} />
        <Meter label="Memory in use" value={m.mac_memory_free === null ? 0 : 1 - m.mac_memory_free / 100} text={m.mac_memory_free === null ? 'Not known' : `${100 - m.mac_memory_free}% of ${m.of_gb} GB`} />
        <p className="muted">It makes the pictures and joins the films. {s.queue.work ? `${count(s.queue.work, 'step')} in the queue.` : 'Nothing is in the queue.'}</p></div></Panel>
      <Panel title="Rented on Colab" note={c.state === 'working' ? <span className="good-text">Working</span> : bad ? <span className="problem-text">Look at it</span> : 'Off'}><div className="system">
        <p className={bad ? 'problem-text' : ''}>{c.sentence}</p>
        {c.since && <><Meter label={`Shots of ${c.job}`} value={(c.made ?? 0) / (c.total || 1)} text={`${c.made} of ${c.total}`} /><Meter label="Units for this job, at most" value={(c.units_now ?? 0) / (c.units_most || 1)} text={`${c.units_now} of ${c.units_most}`} /><p className="muted">{c.machine}, running for {span(now - c.since)}.</p></>}
        <p className="muted">One film may use {c.limit_film ?? 'no fixed number of'} units at most. What is left in the account is shown only by Google.</p></div></Panel>
      <Panel title="Last jobs on Colab" className="is-wide">{c.runs.length ? <Scroll><table className="table"><thead><tr><th>Job</th><th>Card</th><th>Units, at most</th><th>Given back</th><th>When</th></tr></thead>
        <tbody>{c.runs.map(r => <tr key={r.at}><th scope="row">{r.job}<p className="muted system-ended">{r.machine ? r.ended : 'No card was free'}</p></th><td>{r.machine ?? 'None'}</td><td>{r.units}</td><td className={r.given_back ? '' : 'problem-text'}>{r.given_back ? 'Yes' : 'Not confirmed'}</td><td className="muted">{when(r.at)}</td></tr>)}</tbody></table></Scroll> : <p className="quiet">No job was sent to Colab yet.</p>}</Panel>
    </div>
  )
}

function Cost({ s }: { s: System }) {
  const c = s.cost
  return (
    <div className="system-grid">
      <Panel title="Money spent"><div className="system">
        <Meter label="Today" value={c.day_cap ? c.today / c.day_cap : 0} text={`${usd(c.today)} of ${usd(c.day_cap)}`} />
        <Meter label="This month" value={c.month_cap ? c.month / c.month_cap : 0} text={`${usd(c.month)} of ${usd(c.month_cap)}`} />
        <p className="muted">One film can never cost more than {usd(c.film_cap)}. A paid step that would pass a limit is refused before it runs.</p></div></Panel>
      <Panel title="Services"><ul className="plain">{c.services.map(x => <li key={x.name} className="service">
        {x.limit ? <Meter label={x.name} value={(x.used ?? 0) / x.limit} text={`${x.used ?? 'Not known'} of ${x.limit} ${x.unit}`} /> : <p className="system-line"><span>{x.name}</span><span className="muted">{x.used ?? 'Not known'} {x.unit}</span></p>}
        {x.note && <p className="muted">{x.note}</p>}</li>)}</ul></Panel>
      <Panel title="Money by day" className="is-wide"><Columns title="Dollars spent each day" empty="No money was spent in these days." bars={c.days.map(d => ({ label: dayShort(d.day), value: d.usd, text: usd(d.usd) }))} /></Panel>
      <Panel title="Claude work by day" className="is-wide"><Columns title="Tokens used each day, inside your plan" empty="No Claude work in these days." bars={c.days.map(d => ({ label: dayShort(d.day), value: d.tokens, text: tokens(d.tokens) }))} /></Panel>
      <Panel title="By show"><Rows empty="No films in these days." bars={c.by_show.map(b => ({ label: b.show, value: b.tokens, text: tokens(b.tokens), more: `${usd(b.usd)}, ${count(b.films, 'film')}` }))} /></Panel>
      <Panel title="Films that used most">{c.dear.length ? <Scroll><table className="table"><thead><tr><th>Film</th><th>Money</th><th>Claude</th><th>Work time</th></tr></thead>
        <tbody>{c.dear.map(f => <tr key={f.film_id}><th scope="row"><a href={`#/film/${f.film_id}`}>{f.title}</a></th><td>{usd(f.usd)}</td><td>{tokens(f.tokens)}</td><td>{secs(f.seconds)}</td></tr>)}</tbody></table></Scroll> : <p className="quiet">No films in these days.</p>}</Panel>
    </div>
  )
}

function Quality({ s }: { s: System }) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const q = s.quality, o = q.owner
  async function run() {
    setBusy(true); setProblem('')
    try { await post('/system/evals'); say('The tests started. The result comes here.'); refreshAll() } catch (e) { setProblem((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="system-grid">
      <Panel title="Rule tests" note={q.ran ? `Last run ${when(q.ran)}` : 'Not run yet'}>
        <div className="system"><p className="big-number">{q.ran ? <><strong>{q.passed}</strong> of {q.total} passed</> : 'No result yet'}</p>
          <p className="muted">Fixed samples that must pass or fail each rule of your plan. They are free and use no Claude work.</p>
          <div><button className="btn" disabled={busy || q.running} onClick={() => void run()}>{q.running ? 'Running' : 'Run the tests now'}</button></div><Problem>{problem}</Problem></div>
      </Panel>
      <Panel title="Your decisions"><div className="system">
        <Meter label="Approved the first time" value={o.decided ? o.approved_first_time / o.decided : 0} text={o.decided ? `${o.approved_first_time} of ${o.decided}` : 'No decisions yet'} />
        <Meter label="Sent back" value={o.decided ? o.sent_back / o.decided : 0} text={o.decided ? `${o.sent_back} of ${o.decided}` : 'No decisions yet'} />
        {o.reasons.length > 0 && <><h3>What you say most</h3><ul className="plain">{o.reasons.map(r => <li key={r.text} className="system-line"><span>{r.text}</span><span className="muted">{count(r.n, 'time')}</span></li>)}</ul></>}</div></Panel>
      <Panel title="By subject" className="is-wide">{q.groups.length ? <Scroll><table className="table"><thead><tr><th>Subject</th><th>Passed</th><th>Note</th></tr></thead><tbody>{q.groups.map(g => <tr key={g.name}><th scope="row">{g.name}</th>
        <td className={g.passed < g.total ? 'problem-text' : 'good-text'}>{g.passed} of {g.total}</td><td className="muted">{g.note}</td></tr>)}</tbody></table></Scroll> : <p className="quiet">Run the tests to see each subject.</p>}</Panel>
      <Panel title="Results over time" className="is-wide"><Columns title="Share of samples that passed" empty="No results yet." bars={q.history.map(h => ({ label: new Date(h.at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'numeric' }), value: h.total ? h.passed / h.total : 0, text: `${h.passed} of ${h.total}` }))} /></Panel>
    </div>
  )
}

function Faults({ s }: { s: System }) {
  return (
    <div className="system-grid">
      <Panel title="Faults" note={s.faults.length || undefined} className="is-wide">{s.faults.length ? <Scroll><table className="table"><thead><tr><th>What</th><th>Where</th><th>Times</th><th>Last</th></tr></thead>
        <tbody>{s.faults.map(f => <tr key={f.id}><th scope="row">{f.film_id ? <a href={`#/film/${f.film_id}`}>{f.what}</a> : f.what}</th><td className="muted">{f.where}</td><td>{f.n}</td><td className="muted">{when(f.last)}</td></tr>)}</tbody></table></Scroll> : <p className="quiet">No faults in these days.</p>}</Panel>
      <Panel title="How fast each part works" note="Usual, and the slowest 5 of 100" className="is-wide">{s.speed.length ? <Scroll><table className="table"><thead><tr><th>Part</th><th>Usual</th><th>Slowest</th><th>Runs</th><th>Failed</th></tr></thead>
        <tbody>{s.speed.map(p => <tr key={p.name}><th scope="row">{p.name}</th><td>{secs(p.p50)}</td><td>{secs(p.p95)}</td><td>{p.n}</td><td className={p.errors ? 'problem-text' : 'muted'}>{p.errors}</td></tr>)}</tbody></table></Scroll> : <p className="quiet">Nothing was measured yet.</p>}</Panel>
    </div>
  )
}

/** A table that is wider than a phone moves inside its own frame, also with the arrow keys. */
const Scroll = ({ children }: { children: ReactNode }) => <div className="system-scroll" role="region" aria-label="Table" tabIndex={0}>{children}</div>
