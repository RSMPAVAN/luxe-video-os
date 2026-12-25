import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { post } from '../api'
import { refreshAll, say } from '../hooks'

/** One button press: busy while it runs, the plain sentence of the studio when it refuses. */
export function useAct() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = useCallback(async <T,>(path: string, body?: unknown, said = ''): Promise<T | null> => {
    setBusy(true); setError('')
    try {
      const r = await post<T>(path, body ?? {})
      if (said) say(said)
      refreshAll()
      return r
    } catch (e) { setError((e as Error).message); return null } finally { setBusy(false) }
  }, [])
  return { busy, error, setError, run }
}

/** Keeps what he types on the screen and saves it shortly after the last key. Only changed fields are sent. */
export function useDraft<F extends object>(from: F, path: string) {
  const [form, setForm] = useState(from)
  const [state, setState] = useState<'' | 'saving' | 'saved' | 'failed'>('')
  const [error, setError] = useState('')
  const waiting = useRef<Partial<F>>({})
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const save = useCallback(async () => {
    clearTimeout(timer.current)
    const part = waiting.current
    if (!Object.keys(part).length) return true
    waiting.current = {}
    setState('saving')
    try { await post(path, part); setState('saved'); setError(''); refreshAll(); return true }
    catch (e) { waiting.current = { ...part, ...waiting.current }; setState('failed'); setError((e as Error).message); return false }
  }, [path])
  const set = <K extends keyof F>(key: K, value: F[K]) => {
    setForm(f => ({ ...f, [key]: value }))
    waiting.current = { ...waiting.current, [key]: value }
    clearTimeout(timer.current)
    timer.current = setTimeout(() => void save(), 600)
  }
  useEffect(() => () => { void save() }, [save])              // leaving the page loses nothing
  return { form, set, save, error, note: state === 'saving' ? 'Saving' : state === 'saved' ? 'Saved' : state === 'failed' ? 'Not saved' : '' }
}

export interface PathStep { id?: string; key?: string; name?: string; label?: string; state: string; who?: string; day?: string; late?: boolean; what?: string }
const WORD: Record<string, string> = { done: 'Done', now: 'Now', waiting: 'Needs you', queued: 'In the queue', next: 'Later', later: 'Later', skipped: 'Not used', stopped: 'Stopped', blocked: 'Stopped', ready: 'Ready' }
/** The way of one thing from start to end, with where it is now. */
export const Path = ({ steps, label = 'Steps' }: { steps: PathStep[]; label?: string }) => (
  <ol className="plain path-steps" aria-label={label}>{steps.map((s, i) => (
    <li key={s.id ?? s.key ?? s.name ?? i} className={`is-${s.state}`} aria-current={['now', 'waiting', 'blocked', 'stopped'].includes(s.state) ? 'step' : undefined}>
      <span className="path-dot" aria-hidden="true" /><span>{s.name ?? s.label}<span className="sr">, {WORD[s.state] ?? s.state}</span></span>
      {(s.day || s.late) && <span className={s.late ? 'problem-text' : 'muted'}>{s.late ? 'Late' : s.day}</span>}</li>))}</ol>
)

export const Field = ({ label, help, children, wide }: { label: string; help?: ReactNode; children: ReactNode; wide?: boolean }) => (
  <label className={`field ${wide ? 'is-wide' : ''}`}><span className="field-name">{label}</span>{children}{help && <span className="field-help">{help}</span>}</label>
)

export function Upload({ path, label, accept, extra, done = 'The file is added.', kind = 'btn' }: { path: string; label: string; accept?: string; extra?: Record<string, string>; done?: string; kind?: string }) {
  const act = useAct()
  return (
    <div className="upload"><label className={`${kind} ${act.busy ? 'is-busy' : ''}`}><input type="file" className="sr" accept={accept} disabled={act.busy} onChange={e => {
      const f = e.target.files?.[0]
      e.target.value = ''
      if (!f) return
      const form = new FormData()
      form.append('file', f)
      Object.entries(extra ?? {}).forEach(([k, v]) => form.append(k, v))
      void act.run(path, form, done)
    }} />{act.busy ? 'Adding' : label}</label>{act.error && <p className="problem" role="alert">{act.error}</p>}</div>
  )
}

export function Copy({ text, name = 'text' }: { text: string; name?: string }) {
  return <button type="button" className="btn btn-small" onClick={() => { navigator.clipboard.writeText(text).then(() => say(`The ${name.toLowerCase()} is copied.`), () => say('Copying did not work. Select the text and copy it by hand.')) }}>Copy<span className="sr"> {name}</span></button>
}

/** A press that can not be taken back lightly asks once. */
export function Sure({ label, question, yes, onYes, busy, kind = 'btn btn-quiet' }: { label: string; question: string; yes: string; onYes: () => void; busy?: boolean; kind?: string }) {
  const [ask, setAsk] = useState(false)
  return ask ? <div className="box sure" role="group" aria-label={question}><p>{question}</p><div className="btns"><button className="btn btn-red" disabled={busy} onClick={() => { setAsk(false); onYes() }}>{yes}</button><button className="btn btn-quiet" autoFocus onClick={() => setAsk(false)}>Keep it</button></div></div>
    : <button className={kind} disabled={busy} onClick={() => setAsk(true)}>{label}</button>
}

/** What he must do now, big and first. When there is nothing, it says who works. */
export const Now = ({ sentence, need, then, children, tone }: { sentence: string; need?: string; then?: ReactNode; children?: ReactNode; tone?: 'problem' }) => (
  <section className={`now ${need ? 'needs' : ''} ${tone === 'problem' ? 'is-stopped' : ''}`} aria-label="Now"><div><p className="now-sentence">{need || sentence}</p>{need && need !== sentence && <p className="muted">{sentence}</p>}{then && <p className="muted">{then}</p>}</div>{children && <div className="btns">{children}</div>}</section>
)
