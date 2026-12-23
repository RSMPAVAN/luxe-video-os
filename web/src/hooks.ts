import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { get } from './api'

const refreshers = new Set<() => void>()
/** After any button press every open screen asks for fresh data at once. */
export const refreshAll = () => refreshers.forEach(f => f())

export interface Polled<T> { data: T | null; error: string }

/** Asks again every few seconds. The screen changes only when the answer changed. */
export function usePoll<T>(path: string, every = 4000): Polled<T> {
  const [state, setState] = useState<Polled<T> & { path: string }>({ path, data: null, error: '' })
  const last = useRef('')
  const turn = useRef(0)
  const load = useCallback(async () => {
    const mine = ++turn.current
    try {
      const data = await get<T>(path)
      if (mine !== turn.current) return
      const text = JSON.stringify(data)
      if (text === last.current) return
      last.current = text
      setState({ path, data, error: '' })
    } catch (e) {
      if (mine !== turn.current) return
      last.current = ''
      setState(s => ({ path, data: s.path === path ? s.data : null, error: (e as Error).message }))
    }
  }, [path])
  useEffect(() => {
    last.current = ''
    let timer: ReturnType<typeof setTimeout>
    let on = true
    const loop = async () => {
      if (!document.hidden) await load()
      if (on) timer = setTimeout(loop, every)
    }
    void loop()
    const wake = () => { if (!document.hidden) void load() }
    refreshers.add(load)
    document.addEventListener('visibilitychange', wake)
    return () => {
      on = false
      turn.current++
      clearTimeout(timer)
      refreshers.delete(load)
      document.removeEventListener('visibilitychange', wake)
    }
  }, [load, every])
  return state.path === path ? state : { data: null, error: '' }
}

/** The current time in Unix seconds, renewed twice a minute. */
export function useNow(): number {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now() / 1000), 30_000)
    return () => clearInterval(t)
  }, [])
  return now
}

const onHash = (f: () => void) => { window.addEventListener('hashchange', f); return () => window.removeEventListener('hashchange', f) }
/** '#/film/12' becomes ['film', '12']. */
export function useRoute(): string[] {
  const hash = useSyncExternalStore(onHash, () => location.hash)
  return hash.replace(/^#\/?/, '').split('/').filter(Boolean)
}
const wide = '(min-width: 1000px)'
/** Wide enough to put the stages beside what they made. */
export const useWide = () => useSyncExternalStore(f => {
  const m = window.matchMedia?.(wide)
  m?.addEventListener('change', f)
  return () => m?.removeEventListener('change', f)
}, () => window.matchMedia?.(wide).matches ?? true)
export const go = (path: string) => { location.hash = '#/' + path }

// One short message at the bottom after a button press.
let note: { id: number; text: string } | null = null
const noteListeners = new Set<() => void>()
export function say(text: string): void {
  const mine = { id: Date.now() + Math.random(), text }
  note = mine
  noteListeners.forEach(f => f())
  setTimeout(() => { if (note === mine) { note = null; noteListeners.forEach(f => f()) } }, 6000)
}
export const useNote = () =>
  useSyncExternalStore(f => { noteListeners.add(f); return () => { noteListeners.delete(f) } }, () => note)
