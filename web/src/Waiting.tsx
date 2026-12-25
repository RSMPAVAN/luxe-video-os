import { count, language, span, when } from './format'
import { useNow } from './hooks'
import { Preview, Sample } from './parts'
import { draftComments, draftKey, EMPTY, useStored, type Draft } from './store'
import type { Film, Item } from './types'

export const currentVersion = (f: Film) => (f.item.status === 'script_wait' ? f.script : f.final ?? f.script)

/** One thing that waits for the owner. He decides on its page, after he has seen it, so the list has one action only. */
export function WaitingRow({ item }: { item: Item }) {
  const now = useNow()
  const [draft] = useStored<Draft>(draftKey(item), EMPTY)
  const unsent = draftComments(draft).length
  const script = item.status === 'script_wait'
  return (
    <li className="item waiting">
      <Preview item={item} />
      <div className="item-text">
        <h3><a href={`#/film/${item.id}`}>{item.title}</a> <Sample on={item.sample} /></h3>
        <p className="muted">{item.show_name}, {language(item.language)}. Waiting {span(now - item.since)}.{item.due ? ` Goes out ${when(item.due)}.` : ''}</p>
        {item.careful && <p className="careful clamp"><strong>Read carefully.</strong> {item.careful}</p>}
        {unsent > 0 && <p className="unsent">{count(unsent, 'comment')} not sent yet</p>}
      </div>
      <span className="item-kind">{script ? 'Script' : 'Finished film'}</span>
      <a className="btn btn-gold" href={`#/film/${item.id}`}>{script ? 'Read script' : 'Watch film'}</a>
    </li>
  )
}
