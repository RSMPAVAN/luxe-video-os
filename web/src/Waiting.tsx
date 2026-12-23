import { useState } from 'react'
import { get } from './api'
import { count, describe, span, when } from './format'
import { go, useNow } from './hooks'
import { Preview, Problem, Sample } from './parts'
import { openedKey, useStored } from './store'
import type { Film, Item } from './types'
import { useDecide } from './useDecide'

export const currentVersion = (f: Film) => (f.item.status === 'script_wait' ? f.script : f.final ?? f.script)

/** One thing that waits for the owner, with its three buttons. */
export function WaitingRow({ item, first = false }: { item: Item; first?: boolean }) {
  const now = useNow()
  const [seen] = useStored<number | null>(openedKey(item), null)
  const [mode, setMode] = useState<'' | 'rework' | 'reject' | 'unsent'>('')
  const { draft, setDraft, comments, busy, error, setError, send } = useDecide(item)
  const open = () => go(`film/${item.id}`)

  // Rework and Reject are allowed without opening, so the newest version is asked for at that moment.
  async function sendNewest(decision: 'rework' | 'reject') {
    if (decision === 'rework' && !comments.length) return void send('rework', 0)
    try {
      const v = seen ?? currentVersion(await get<Film>(`/films/${item.id}`))?.id
      if (v == null) return setError('There is no version to decide on yet.')
      await send(decision, v)
    } catch (e) { setError((e as Error).message) }
  }
  function approve() {
    if (seen === null) return open()
    if (comments.length) return setMode('unsent')
    void send('approve', seen)
  }
  const close = () => { setMode(''); setError('') }

  return (
    <li className={`waiting ${first ? 'is-first' : ''}`}>
      <button className="waiting-open" onClick={open} aria-label={`Open ${item.title}`}><Preview item={item} /></button>
      <div className="waiting-text">
        <h3><a href={`#/film/${item.id}`}>{item.title}</a> <Sample on={item.sample} /></h3>
        <p className="muted">{describe(item)}</p>
        <p className="muted">Waiting {span(now - item.since)}{item.due ? `, planned for ${when(item.due)}` : ''}</p>
        {item.careful && <p className="careful clamp"><strong>Read carefully.</strong> {item.careful}</p>}
        {!mode && comments.length > 0 && <p className="unsent">{count(comments.length, 'comment')} not sent yet</p>}
      </div>
      <div className="waiting-actions">
        {mode === '' && <>
          <button className={`btn ${first ? 'btn-gold' : 'btn-gold-line'}`} disabled={busy} onClick={approve} title={seen === null ? 'Opens it first, so you see it before you approve' : undefined}>Approve</button>
          <button className="btn" disabled={busy} onClick={() => setMode('rework')}>Rework with my comments</button>
          <button className="btn btn-quiet" disabled={busy} onClick={() => setMode('reject')}>Reject</button>
        </>}
        {mode === 'rework' && (
          <form className="box" onSubmit={e => { e.preventDefault(); void sendNewest('rework') }}>
            <label htmlFor={`c${item.id}`}>What should change?</label>
            <textarea id={`c${item.id}`} rows={3} autoFocus value={draft.general} onChange={e => { setError(''); setDraft(d => ({ ...d, general: e.target.value })) }} />
            {draft.saved.length > 0 && <p className="muted">Your {count(draft.saved.length, 'saved comment')} will be sent too.</p>}
            <div className="btns"><button className="btn btn-teal" disabled={busy}>Send to the crew</button><button type="button" className="btn btn-quiet" onClick={close}>Close</button></div>
          </form>
        )}
        {mode === 'reject' && (
          <div className="box" role="group" aria-label="Confirm reject">
            <p>Reject this for good? It will not be made or posted. Its files are kept.</p>
            <div className="btns"><button className="btn btn-red" disabled={busy} onClick={() => void sendNewest('reject')}>Yes, reject it</button><button className="btn btn-quiet" autoFocus onClick={close}>Keep it</button></div>
          </div>
        )}
        {mode === 'unsent' && (
          <div className="box" role="group" aria-label="Comments not sent">
            <p>You wrote {count(comments.length, 'comment')} that the crew has not seen. Approving leaves {comments.length === 1 ? 'it' : 'them'} out.</p>
            <div className="btns"><button className="btn btn-teal" disabled={busy} onClick={() => void sendNewest('rework')}>Send for rework</button><button className="btn" disabled={busy} onClick={() => void send('approve', seen!)}>Approve anyway</button><button className="btn btn-quiet" onClick={close}>Close</button></div>
          </div>
        )}
        <Problem>{error}</Problem>
      </div>
    </li>
  )
}
