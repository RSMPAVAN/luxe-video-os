import { useState } from 'react'
import { decide } from './api'
import { itemStatus, waitsForPictures } from './format'
import { refreshAll, say } from './hooks'
import { draftComments, draftKey, EMPTY, useStored, write, type Draft } from './store'
import type { Decision, Item } from './types'

const DONE: Record<Decision, (i: Item) => string> = {
  approve: i => i.status === 'script_wait' ? 'Approved. Production starts now.' : 'Approved. It goes out at its planned time, or to the release folder.',
  rework: () => 'Sent. The crew makes a new version from your comments.',
  reject: () => 'Rejected. The files are kept.',
}

/** One place for the three buttons, used by the list and by the review screen. */
export function useDecide(item: Item, after?: () => void) {
  const [draft, setDraft] = useStored<Draft>(draftKey(item), EMPTY)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const comments = draftComments(draft)

  async function send(decision: Decision, versionId: number): Promise<boolean> {
    if (busy) return false
    if (decision === 'rework' && !comments.length) {
      setError('Write at least one comment, so the crew knows what to change.')
      return false
    }
    setBusy(true)
    setError('')
    try {
      const next = await decide(item.id, { version_id: versionId, decision, comments: decision === 'rework' ? comments : [], words: '' })
      write(draftKey(item), undefined)
      say(waitsForPictures(next) ? `${itemStatus(next)}.` : DONE[decision](item))
      refreshAll()
      after?.()
      return true
    } catch (e) {
      setError((e as Error).message)
      return false
    } finally {
      setBusy(false)
    }
  }
  return { draft, setDraft, comments, busy, error, setError, send }
}
