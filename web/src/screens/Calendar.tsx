import { useRef, useState } from 'react'
import { acceptCalendar, ApiError, checkCalendar } from '../api'
import { count, dayName, isoDay, isWaiting, itemStatus, monthName } from '../format'
import { refreshAll, say, usePoll } from '../hooks'
import { Fold, Loading, Page, Tabs, Problem, Sample, StatusText } from '../parts'
import { useStored } from '../store'
import type { CalendarRow, CheckedRow, Shows } from '../types'

const FIELDS = ['date', 'show', 'topic', 'language', 'platforms', 'notes'] as const
const NAMES: Record<(typeof FIELDS)[number], string> = { date: 'Date', show: 'Show', topic: 'Topic', language: 'Language', platforms: 'Platforms', notes: 'Notes' }
interface Upload { rows: CheckedRow[]; edited: boolean }

/** The core checks files, so rows fixed on the screen are sent back to it as a file. */
export function toCsv(rows: CheckedRow[]): File {
  const cell = (s: string) => `"${s.replaceAll('"', '""')}"`
  return new File([[FIELDS.join(','), ...rows.map(r => FIELDS.map(f => cell(r[f] ?? '')).join(','))].join('\n')], 'fixed.csv', { type: 'text/csv' })
}

export function Calendar() {
  const { data, error } = usePoll<{ rows: CalendarRow[] }>('/calendar', 8000)
  const [upload, setUpload] = useStored<Upload | null>('calendar-upload', null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const [page, setPage] = useState(0)
  const file = useRef<HTMLInputElement>(null)

  async function check(f: File) {
    setBusy(true); setProblem('')
    try { setUpload({ rows: (await checkCalendar(f)).rows, edited: false }) }
    catch (e) { setProblem((e as ApiError).message) } finally { setBusy(false) }
  }
  async function accept() {
    if (!upload) return
    setBusy(true); setProblem('')
    try { await acceptCalendar(upload.rows); say(`${count(upload.rows.length, 'film')} added to the calendar.`); setUpload(null); refreshAll() }
    catch (e) { setProblem((e as ApiError).message) } finally { setBusy(false) }
  }

  const picker = (
    <div className="head-actions">
      <input ref={file} type="file" accept=".csv,.xlsx" className="sr" tabIndex={-1} aria-label="Calendar file" onChange={e => { const f = e.target.files?.[0]; if (f) void check(f); e.target.value = '' }} />
      <button className={`btn ${upload ? '' : 'btn-teal'}`} disabled={busy} onClick={() => file.current?.click()}>{upload ? 'Choose another file' : 'Upload a calendar'}</button>
    </div>
  )
  if (upload) {
    return (
      <Page title="Check the new calendar" lead="Nothing is saved until you accept." side={picker}>
        <Problem>{problem}</Problem>
        <Fix upload={upload} set={setUpload} busy={busy} check={() => void check(toCsv(upload.rows))} accept={() => void accept()} />
      </Page>
    )
  }

  const start = new Date(); start.setHours(0, 0, 0, 0); start.setDate(start.getDate() + page * 30)
  const days = Array.from({ length: 30 }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i))
  const rows = data?.rows ?? []
  const shown = rows.filter(r => r.date >= isoDay(days[0]!) && r.date <= isoDay(days[29]!)).length
  const later = rows.filter(r => r.date > isoDay(days[29]!)).length
  return (
    <Page title="Schedule" lead={data ? `${count(shown, 'film')} planned in these 30 days${later ? `, ${later} after that` : ''}.` : undefined} side={picker}>
      <Tabs label="Schedule" here="calendar" tabs={[['calendar', 'Plan'], ['releases', 'Releases']]} />
      <Problem>{problem}</Problem>
      <Loading error={error} has={!!data} />
      {data && <>
        <div className="pager">
          <button className="btn btn-quiet" disabled={page === 0} onClick={() => setPage(page - 1)}>Earlier</button>
          <strong>{days[0]!.getDate()} {monthName(days[0]!)} to {days[29]!.getDate()} {monthName(days[29]!)}</strong>
          <button className="btn btn-quiet" onClick={() => setPage(page + 1)}>Later</button>
        </div>
        <ol className="plain month">
          {days.map((d, i) => {
            const mine = rows.filter(r => r.date === isoDay(d))
            return (
              <li key={i} className={`day ${mine.length ? '' : 'is-empty'} ${page === 0 && i === 0 ? 'is-today' : ''}`} style={i === 0 ? { '--start': (d.getDay() + 6) % 7 + 1 } as React.CSSProperties : undefined}>
                <p className="day-name"><span>{page === 0 && i === 0 ? <em>Today</em> : dayName(d).slice(0, 3)}</span> <b>{d.getDate()}</b>{(i === 0 || d.getDate() === 1) && <span> {monthName(d)}</span>}</p>
                {mine.map(r => <Entry key={r.id} row={r} />)}
                {!mine.length && <p className="muted nothing">Nothing planned</p>}
              </li>
            )
          })}
        </ol>
      </>}
    </Page>
  )
}

function Entry({ row: r }: { row: CalendarRow }) {
  const inside = <>
    <strong>{r.topic || r.item?.title || 'Topic to choose'}</strong>
    <span className="muted">{r.show_name}</span>
    {r.item ? <StatusText status={r.item.status} text={itemStatus(r.item)} /> : <span className="status">Planned</span>} <Sample on={r.sample} />
  </>
  return r.item ? <a className={`entry ${isWaiting(r.item.status) ? 'is-waiting' : ''}`} href={`#/film/${r.item.id}`}>{inside}</a> : <div className="entry">{inside}</div>
}

function Fix({ upload, set, busy, check, accept }: { upload: Upload; set: (u: Upload | null) => void; busy: boolean; check: () => void; accept: () => void }) {
  const shows = usePoll<Shows>('/shows', 60_000).data?.shows ?? []
  const bad = upload.rows.filter(r => r.problems.length).length
  const change = (i: number, k: (typeof FIELDS)[number], v: string) => set({ edited: true, rows: upload.rows.map((r, n) => (n === i ? { ...r, [k]: v } : r)) })
  const n = upload.rows.length
  const line = (r: CheckedRow, i: number) => (
    <li key={i} className={r.problems.length ? 'has-problem' : ''}>
      {r.problems.length > 0 && <ul className="plain problem-text">{r.problems.map(p => <li key={p}>{p}</li>)}</ul>}
      <div className="fix-row">
        {FIELDS.map(k => (
          <label key={k} className={`f-${k}`}>{NAMES[k]}
            {k === 'show' ? (
              <select value={r.show} onChange={e => change(i, k, e.target.value)}>
                {!shows.some(s => s.name === r.show) && <option value={r.show}>{r.show || 'Choose a show'}</option>}
                {shows.map(s => <option key={s.id}>{s.name}</option>)}
              </select>
            ) : k === 'language' ? (
              <select value={r.language} onChange={e => change(i, k, e.target.value)}>
                {!['Telugu', 'English', 'Telugu+English'].includes(r.language) && <option value={r.language}>{r.language || 'Choose'}</option>}
                <option value="Telugu+English">Telugu and English</option><option>Telugu</option><option>English</option>
              </select>
            ) : <input type={k === 'date' && /^(\d{4}-\d\d-\d\d)?$/.test(r.date) ? 'date' : 'text'} value={r[k]} onChange={e => change(i, k, e.target.value)} />}
          </label>
        ))}
        <button className="btn btn-quiet" onClick={() => set({ edited: true, rows: upload.rows.filter((_, n) => n !== i) })} aria-label={`Remove row ${i + 1}`}>Remove</button>
      </div>
    </li>
  )
  return (
    <>
      <div className="fix-bar">
        <p><strong>{!n ? 'There are no rows left.' : upload.edited ? 'You changed something. Check it again.' : bad ? `${bad} of ${count(n, 'row')} need a fix.` : `All ${count(n, 'row')} are fine.`}</strong></p>
        <div className="btns">
          {n > 0 && (upload.edited || !bad) && (upload.edited
            ? <button className="btn btn-teal" disabled={busy} onClick={check}>Check again</button>
            : <button className="btn btn-teal" disabled={busy} onClick={accept}>Accept {count(n, 'film')}</button>)}
          {bad > 0 && bad < n && <button className="btn" disabled={busy} onClick={() => set({ edited: true, rows: upload.rows.filter(r => !r.problems.length) })}>Leave out the {count(bad, 'row')} with problems</button>}
          <button className="btn btn-quiet" onClick={() => set(null)}>Cancel</button>
        </div>
      </div>
      {bad > 0 && <ul className="plain fix">{upload.rows.map((r, i) => r.problems.length > 0 && line(r, i))}</ul>}
      {n > bad && <Fold key={bad ? 'some' : 'all'} title={bad ? 'Rows without problems' : 'All rows'} note={String(n - bad)} open={!bad && n < 8}><ul className="plain fix">{upload.rows.map((r, i) => r.problems.length === 0 && line(r, i))}</ul></Fold>}
    </>
  )
}
