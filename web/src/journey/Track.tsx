import type { Item, ShortJourney, StageState } from '../types'
import { STATE } from './Line'

/** The owner's own steps, the same words on every page. The fine stages are on the page of the film. */
export const PHASES = [
  ['Plan', ['idea']], ['Script', ['research', 'story', 'script']], ['Your yes', ['yes_script']],
  ['Making', ['places', 'shots', 'sound', 'edit', 'checks']], ['Your yes', ['yes_final']], ['Release', ['ready', 'posted']],
] as const
const RANK: StageState[] = ['blocked', 'waiting', 'now', 'queued', 'ready', 'next', 'ended']

export function phases(j: ShortJourney): { name: string; state: StageState; at: string }[] {
  const by = new Map(j.stages.map(s => [s.id, s]))
  if (!by.has('yes_script')) return j.stages.map(s => ({ name: s.name, state: s.state, at: s.name }))        // news has its own short path
  return PHASES.map(([name, ids]) => {
    const mine = ids.flatMap(i => by.get(i) ?? [])
    const top = RANK.flatMap(r => mine.filter(s => s.state === r))[0]
    const state = top?.state ?? (mine.every(s => s.state === 'done' || s.state === 'skipped') ? 'done' : mine.some(s => s.state === 'done') ? 'now' : 'later')
    return { name, state, at: top?.name ?? name }
  })
}
/** The phase that holds the film now, also when it is only waiting to start. */
const now = (j: ShortJourney) => {
  const own = j.stages.some(s => s.id === 'yes_script')
  return own ? PHASES.findIndex(([, ids]) => (ids as readonly string[]).includes(j.here)) : j.stages.findIndex(s => s.id === j.here)
}
export const phaseOf = (i: Item & { journey?: ShortJourney }) => i.journey ? now(i.journey) : -1

/** Where a film is, as one bar. The words under it say the same, so colour is never the only sign. */
export function Track({ journey }: { journey: ShortJourney }) {
  const all = phases(journey)
  const at = now(journey)
  const here = all[at]
  return (
    <div className="track" role="img" aria-label={here ? `Step ${at + 1} of ${all.length}: ${here.name}, ${STATE[here.state].toLowerCase()}` : 'Not started'}>
      <span className="track-bar">{all.map((p, i) => <i key={i} className={`is-${p.state}`} />)}</span>
      <span className="track-names">{all.map((p, i) => <span key={i} className={i === at ? `is-here is-${p.state}` : ''}>{p.name}</span>)}</span>
    </div>
  )
}
