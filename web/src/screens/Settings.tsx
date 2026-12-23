import { useState } from 'react'
import { clearSample } from '../api'
import { percent, when, words } from '../format'
import { refreshAll, say, usePoll } from '../hooks'
import { Loading, Page, Problem } from '../parts'
import type { Health, Home, Settings } from '../types'

const NAMES: Record<string, string> = {
  film_limit_usd: 'Most money for one film', reserve_target: 'Films in reserve before daily posting', reserve_warning: 'Warn me when the reserve is at',
  parallel_films: 'Films made at the same time', film_seconds: 'Length of a film', loudness_lufs: 'Loudness of a film',
}
function show(key: string, v: unknown): string {
  if (key.endsWith('_usd') && typeof v === 'number') return `$${v.toFixed(2)}`
  if (key === 'film_seconds' && Array.isArray(v)) return `${v[0]} to ${v[1]} seconds`
  if (key === 'loudness_lufs') return `${v} LUFS`
  if (Array.isArray(v)) return v.map(x => (typeof x === 'object' ? JSON.stringify(x) : String(x))).join(', ')
  if (typeof v === 'boolean') return v ? 'Yes' : 'No'
  return v === null || v === undefined ? 'Not known' : String(v)
}
/** Shows any nested list of names and values, because prices are free-form. */
function Values({ data, money = false }: { data: Record<string, unknown>; money?: boolean }) {
  return <>{Object.entries(data).map(([k, v]) => v && typeof v === 'object' && !Array.isArray(v)
    ? <li key={k} className="stack"><strong>{NAMES[k] ?? words(k)}</strong><ul className="plain rows"><Values data={v as Record<string, unknown>} money={money} /></ul></li>
    : <li key={k} className="pair"><span>{NAMES[k] ?? words(k)}</span><span className="muted">{money && typeof v === 'number' ? `$${v}` : show(k, v)}</span></li>)}</>
}

export function SettingsScreen() {
  const { data: s, error } = usePoll<Settings>('/settings', 10_000)
  const health = usePoll<Health>('/health', 15_000).data
  const claude = usePoll<Home>('/home', 10_000).data?.claude
  const [ask, setAsk] = useState(false)
  const [problem, setProblem] = useState('')
  async function clear() {
    try { await clearSample(); setAsk(false); say('The sample items are gone from your lists.'); refreshAll() } catch (e) { setProblem((e as Error).message) }
  }
  const services = s ? ((s.prices.services as Record<string, unknown> | null | undefined) ?? s.prices) : {}
  return (
    <Page title="Settings">
      <Loading error={error} has={!!s} />
      <div className="settings">
        {health && <section><h2>Health</h2><ul className="plain rows">{health.checks.map(c => (
          <li key={c.name} className="pair"><span>{c.name}{c.help && <span className="muted step-error">{c.help}</span>}</span>
            <span className={c.ok === false ? 'problem-text' : c.ok ? 'good-text' : 'muted'}>{c.ok === false ? 'Needs attention' : c.ok ? 'Fine' : 'Not needed yet'}{c.value && <span className="muted">, {c.value}</span>}</span></li>))}</ul></section>}
        {claude && <section><h2>Claude limit</h2><ul className="plain rows">
          <li className="pair"><span>5-hour limit</span><span className="muted">{claude.five === null ? 'Not known yet' : `${percent(claude.five)} used`}{claude.five_resets ? `, starts again ${when(claude.five_resets)}` : ''}</span></li>
          <li className="pair"><span>Weekly limit</span><span className="muted">{claude.week === null ? 'Not known yet' : `${percent(claude.week)} used`}{claude.week_resets ? `, starts again ${when(claude.week_resets)}` : ''}</span></li></ul></section>}
        {s && <>
          <section><h2>Limits</h2><ul className="plain rows"><Values data={s.limits} /></ul></section>
          <section><h2>Paid services</h2>{Object.keys(services).length ? <ul className="plain rows"><Values data={services} money /></ul> : <p className="muted">None. Everything runs free on this Mac, and paid calls are refused.</p>}</section>
          <section><h2>Backups</h2>{s.backups.length ? <ul className="plain rows">{s.backups.slice(0, 7).map(b => <li key={b.name} className="pair"><span>{when(b.at)}</span><span className="muted">{b.mb < 1 ? 'less than 1' : Math.round(b.mb)} MB</span></li>)}</ul> : <p className="muted">No backup yet. One is made every day.</p>}</section>
          <section><h2>This Mac</h2><ul className="plain rows">
            <li className="pair"><span>Start when you log in</span><span className="muted">{s.start_at_login ? 'On' : 'Off'}</span></li>
            <li className="stack"><span>Your files are in</span><p className="muted path">{s.data_folder}</p></li></ul></section>
          {s.sample && <section><h2>Sample items</h2><p className="muted">They only show how the app works.</p>
            {ask ? <div className="box"><p>Remove all sample items from your lists?</p><div className="btns"><button className="btn btn-teal" onClick={() => void clear()}>Yes, remove them</button><button className="btn btn-quiet" onClick={() => setAsk(false)}>Keep them</button></div></div>
              : <button className="btn" onClick={() => setAsk(true)}>Remove sample items</button>}<Problem>{problem}</Problem></section>}
        </>}
      </div>
    </Page>
  )
}
