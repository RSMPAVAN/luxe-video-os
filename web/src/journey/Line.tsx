import type { ReactNode } from 'react'
import type { Item, ShortJourney, StageState } from '../types'
import { itemStatus, when } from '../format'
import { Sample } from '../parts'

export const STATE: Record<StageState, string> = {
  done: 'Done', now: 'Working now', queued: 'In the queue', next: 'Next', waiting: 'Needs you', ready: 'Ready', later: 'Later', skipped: 'Not used', blocked: 'Stopped', ended: 'Ended here',
}

/** Every state has its own shape, so colour is never the only difference. */
export function Marker({ state }: { state: StageState }) {
  const shape: Record<StageState, ReactNode> = {
    done: <><circle cx="14" cy="14" r="10" className="fill" /><path d="M9.5 14.5l3.2 3.2 6-7" className="cut" /></>,
    now: <><circle cx="14" cy="14" r="11" className="ring" /><circle cx="14" cy="14" r="5.5" className="fill pulse" /></>,
    queued: <><circle cx="14" cy="14" r="11" className="ring" /><path d="M14 8v6.5l4 2.5" className="ring" /></>,
    next: <circle cx="14" cy="14" r="8" className="ring" />,
    waiting: <><rect x="7" y="1" width="14" height="26" rx="7" className="fill" /><path d="M14 7v8M14 19.5v.6" className="cut" /></>,
    ready: <><circle cx="14" cy="14" r="10" className="fill" /><path d="M12 9.5l5.5 4.5-5.5 4.5z" className="cut" /></>,
    later: <circle cx="14" cy="14" r="4" className="ring" />,
    skipped: <path d="M9 14h10" className="ring" />,
    blocked: <><rect x="4" y="4" width="20" height="20" rx="2" className="ring" /><path d="M10 10l8 8M18 10l-8 8" className="ring" /></>,
    ended: <rect x="7" y="7" width="14" height="14" rx="1" className="fill" />,
  }
  return <svg className={`marker is-${state}`} viewBox="0 0 28 28" width="28" height="28" aria-hidden="true">{shape[state]}</svg>
}

export function spoken(j: ShortJourney): string {
  const at = j.stages.findIndex(s => s.id === j.here)
  const s = j.stages[at]
  return s ? `Stage ${at + 1} of ${j.stages.length}: ${s.name}` : ''
}

/** The whole journey on one line. A screen reader hears where it is; the film page has the full list. */
export function Line({ journey: j }: { journey: ShortJourney }) {
  const next = j.stages.find(s => s.state === 'next' && s.id !== j.here)
  const at = j.stages.find(s => s.id === j.here)
  return (
    <div className="line-of" role="img" aria-label={`${spoken(j)}, ${at ? STATE[at.state].toLowerCase() : ''}.${next ? ` Next: ${next.name}.` : ''}`} style={{ '--n': j.stages.length } as React.CSSProperties}>
      {j.stages.map(s => <span key={s.id} className={`stop is-${s.state}${s.id === j.here ? ' is-here' : ''}`}><Marker state={s.state} /></span>)}
    </div>
  )
}

/** Many films under the same stage names, so the eye can go down as well as across. */
export function OnTheWay({ items }: { items: Item[] }) {
  const rows = items.filter((i): i is Item & { journey: ShortJourney } => !!i.journey)
  // an older server sends no journey: say at least what the film is doing
  if (!rows.length) return <ul className="plain way">{items.map(i => <li key={i.id}><h3><a href={`#/film/${i.id}`}>{i.title}</a></h3><p>{itemStatus(i)}</p></li>)}</ul>
  const names = rows[0]!.journey.stages
  const used = (Object.keys(STATE) as StageState[]).filter(s => rows.some(r => r.journey.stages.some(x => x.state === s)))
  return (
    <>
      <ul className="plain legend" aria-label="What the signs mean">{used.map(s => <li key={s}><Marker state={s} />{STATE[s]}</li>)}</ul>
      <div className="way-names" aria-hidden="true" style={{ '--n': names.length } as React.CSSProperties}>{names.map(s => <span key={s.id}>{s.name.replace(/^Your yes.*/, 'Your yes')}</span>)}</div>
      <ul className="plain way">
        {rows.map(i => {
          const here = i.journey.stages.find(s => s.id === i.journey.here)
          return (
            <li key={i.id}>
              <h3><a href={`#/film/${i.id}`}>{i.title}</a> <Sample on={i.sample} /></h3>
              {i.due && <p className="muted way-due">Planned for {when(i.due)}</p>}
              <p className={here?.state === 'waiting' ? 'gold-text' : here?.state === 'blocked' ? 'problem-text' : ''}>{i.journey.sentence}</p>
              <Line journey={i.journey} />
              <p className="muted way-where">{spoken(i.journey)}</p>
            </li>
          )
        })}
      </ul>
    </>
  )
}
