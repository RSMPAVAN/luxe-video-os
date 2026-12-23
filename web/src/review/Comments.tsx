import { useRef, type RefObject } from 'react'
import { mmss } from '../format'
import { Tick } from '../parts'
import type { Item } from '../types'
import type { useDecide } from '../useDecide'
import type { PlayerHandle } from './Player'

const SPOKEN = 'This changes the spoken words'

export function CommentPanel({ item, decide, generalRef, timed, player }: {
  item: Item; decide: ReturnType<typeof useDecide>; generalRef: RefObject<HTMLTextAreaElement | null>; timed: boolean; player?: RefObject<PlayerHandle | null>
}) {
  const { draft, setDraft, setError } = decide
  const box = useRef<HTMLTextAreaElement>(null)
  const final = item.status === 'final_wait' && item.kind !== 'post'

  function start() {                                  // pause, and remember the second he stopped at
    const t = Math.round((player?.current?.pause() ?? 0) * 10) / 10
    setDraft(d => d.now?.text.trim() ? d : { ...d, now: { t, text: '', words: false } })
    setTimeout(() => box.current?.focus())
  }
  const save = () => setDraft(d => d.now?.text.trim()
    ? { ...d, saved: [...d.saved, { t: d.now.t, text: d.now.text.trim(), changes_words: d.now.words }].sort((a, b) => (a.t ?? 0) - (b.t ?? 0)), now: null } : d)

  return (
    <section className="comments" aria-labelledby="comments">
      <h2 id="comments">Your comments</h2>
      {timed && <>
        {draft.saved.length > 0 && <ul className="plain rows">{draft.saved.map((c, i) => (
          <li key={i} className="saved">
            <button className="stamp" onClick={() => c.t !== null && player?.current?.seek(c.t)} aria-label={`Go to ${mmss(c.t ?? 0)}`}>{mmss(c.t ?? 0)}</button>
            <span>{c.text}{c.changes_words && <span className="muted"> (changes the spoken words)</span>}</span>
            <button className="btn btn-quiet btn-small" onClick={() => setDraft(d => ({ ...d, saved: d.saved.filter((_, k) => k !== i) }))} aria-label={`Remove the comment at ${mmss(c.t ?? 0)}`}>Remove</button>
          </li>))}</ul>}
        {draft.now ? (
          <div className="box">
            <label htmlFor="timed">Comment at {mmss(draft.now.t)}</label>
            <textarea id="timed" ref={box} rows={3} value={draft.now.text} placeholder="For example: make the ship bigger"
              onChange={e => { setError(''); setDraft(d => ({ ...d, now: d.now && { ...d.now, text: e.target.value } })) }}
              onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) save() }} />
            <Tick label={SPOKEN} on={draft.now.words} onChange={words => setDraft(d => ({ ...d, now: d.now && { ...d.now, words } }))} />
            <div className="btns"><button className="btn" onClick={save}>Keep this comment</button><button className="btn btn-quiet" onClick={() => setDraft(d => ({ ...d, now: null }))}>Discard</button></div>
          </div>
        ) : <button className="btn btn-wide" onClick={start}>Pause and comment here</button>}
      </>}
      <div className="box">
        <label htmlFor="general">{timed ? 'About the whole film' : item.kind === 'post' ? 'What should change in this post?' : 'What should change in this script?'}</label>
        <textarea id="general" ref={generalRef} rows={timed ? 3 : 5} value={draft.general} placeholder={timed ? 'For example: the music is too loud' : ''}
          onChange={e => { setError(''); setDraft(d => ({ ...d, general: e.target.value })) }} />
        {final && <Tick label={SPOKEN} on={draft.generalWords} onChange={generalWords => setDraft(d => ({ ...d, generalWords }))} />}
      </div>
      {final && (draft.generalWords || draft.now?.words || draft.saved.some(c => c.changes_words)) && <p className="muted">The script comes back to you first, then the film is made again.</p>}
      <p className="muted">Comments are kept on this Mac until you send them.</p>
    </section>
  )
}
