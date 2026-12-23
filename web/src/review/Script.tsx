import { useState } from 'react'
import { saveLines } from '../api'
import { refreshAll, say } from '../hooks'
import { Choice } from '../parts'
import { itemKey, useStored, write } from '../store'
import type { Item, Line, LineEdit, Source, Version } from '../types'

type Edits = Record<string, LineEdit>
const NONE: Edits = {}

/** Edits by hand, kept while he types and sent together. */
export function useEdits(item: Item, version: Version | null, on: boolean) {
  const key = `edits:${itemKey(item)}`
  const [all, set] = useStored<Edits>(key, NONE)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const lines = version?.script?.lines ?? []
  const changed = lines.flatMap(l => { const e = all[l.id]; return e && (e.te !== l.te || e.te_script !== l.te_script || e.en !== l.en) ? [e] : [] })
  return {
    on, busy, error, changed: on ? changed : [],
    of: (l: Line): LineEdit | undefined => all[l.id],
    change: (l: Line, part: Partial<LineEdit>) => { setError(''); set(old => ({ ...old, [l.id]: { ...(old[l.id] ?? { id: l.id, te: l.te, te_script: l.te_script, en: l.en }), ...part } })) },
    drop: (l: Line) => set(old => { const { [String(l.id)]: _, ...rest } = old; return rest }),
    undo: () => { setError(''); write(key, undefined) },
    async save() {
      if (!version || busy) return
      if (changed.some(e => !e.te.trim() || !e.te_script.trim() || !e.en.trim())) return setError('A line cannot be empty. To remove a line, send the script back with a comment.')
      setBusy(true); setError('')
      try {
        await saveLines(item.id, version.id, changed)
        write(key, undefined)
        say('Saved as a new version. It still needs your approval.')
        refreshAll()
      } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
    },
  }
}

export function ScriptReader({ version, edits }: { version: Version; edits?: ReturnType<typeof useEdits> }) {
  const [letters, setLetters] = useStored<'latin' | 'telugu'>('letters', 'latin')
  const [source, setSource] = useState<string | null>(null)
  const { lines = [], sources = [] } = version.script ?? {}
  if (!lines.length) return <p className="muted">The script text is not available.</p>
  return (
    <section className="script" aria-label="Lines of the script">
      <div className="script-top">
        <h3>Telugu and its meaning</h3>
        <Choice label="Letters" value={letters} onChange={setLetters} options={[['latin', 'English letters'], ['telugu', 'తెలుగు']]} />
      </div>
      <ol className="plain">
        {lines.map((l, i) => {
          const e = edits?.of(l)
          const open = source?.startsWith(`${l.id}:`) ? sources.find(s => `${l.id}:${s.number}` === source) : undefined
          return (
            <li key={l.id} className="line">
              <span className="line-no">{i + 1}</span>
              {(l.speaker || l.feeling) && <p className="who">{l.speaker && <strong>{l.speaker}</strong>}{l.speaker && l.feeling ? ', ' : ''}{l.feeling && <span className="muted">{l.feeling.toLowerCase()}</span>}</p>}
              {e && edits?.on ? <EditLine line={l} value={e} edits={edits} /> : <>
                {letters === 'telugu' ? <p className="te" lang="te">{l.te_script}</p> : <p className="te" lang="te-Latn">{l.te}</p>}
                <p className="en">{l.en}</p>
                {l.picture && <p className="picture"><span className="sr">What we see: </span>{l.picture}</p>}
                {edits?.on && <button className="btn btn-quiet btn-small line-edit" onClick={() => edits.change(l, {})} aria-label={`Edit line ${i + 1}`}>Edit</button>}
                {(l.sources.length > 0 || l.factual) && <div className="line-foot">
                  {l.sources.map(n => <button key={n} className="source-no" aria-expanded={source === `${l.id}:${n}`} onClick={() => setSource(source === `${l.id}:${n}` ? null : `${l.id}:${n}`)}>Source {n}</button>)}
                  {l.factual && !l.sources.length && <span className="problem-text">No source for this fact</span>}
                </div>}
                {source?.startsWith(`${l.id}:`) && <SourceCard source={open} />}
              </>}
            </li>
          )
        })}
      </ol>
      {sources.length > 0 && <p className="muted">{sources.length} sources in all. Press a source number to see what it says.</p>}
    </section>
  )
}

function SourceCard({ source: s }: { source?: Source }) {
  if (!s) return <p className="source problem-text">This source is missing from the list.</p>
  const safe = s.link && /^https?:/i.test(s.link)
  return (
    <div className="source">
      <p><strong>{s.title || `Source ${s.number}`}</strong></p>
      {s.claim && <p>{s.claim}</p>}
      {s.confidence && <p className="muted">How sure we are: {s.confidence}</p>}
      {safe && <a href={s.link!} target="_blank" rel="noreferrer">Open the source</a>}
    </div>
  )
}

function EditLine({ line, value, edits }: { line: Line; value: LineEdit; edits: ReturnType<typeof useEdits> }) {
  const field = (k: 'te' | 'te_script' | 'en', label: string, lang: string) => (
    <label key={k}>{label}<textarea rows={2} lang={lang} value={value[k]} autoFocus={k === 'te'} onChange={e => edits.change(line, { [k]: e.target.value })} /></label>
  )
  return (
    <div className="edit-line">
      {field('te', 'Telugu in English letters', 'te-Latn')}
      {field('te_script', 'Telugu script', 'te')}
      {field('en', 'English meaning', 'en')}
      <p className="muted">Change all three so they say the same thing.</p>
      <button className="btn btn-quiet btn-small" onClick={() => edits.drop(line)}>Undo this line</button>
    </div>
  )
}
