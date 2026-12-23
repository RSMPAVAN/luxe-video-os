import { useCallback, useSyncExternalStore } from 'react'
import type { Item, NewComment } from './types'

// Everything the owner types is kept here and on this Mac, so polling, a closed window or a restart loses nothing.
const memory = new Map<string, unknown>()
const listeners = new Set<() => void>()
const KEY = 'luxe:'

function read<T>(key: string, empty: T): T {
  if (!memory.has(key)) {
    let value: unknown = empty
    try {
      const raw = localStorage.getItem(KEY + key)
      if (raw) value = JSON.parse(raw)
    } catch { /* storage is off: memory still works */ }
    memory.set(key, value)
  }
  return memory.get(key) as T
}
export function write(key: string, value: unknown): void {
  if (value === undefined) memory.delete(key)
  else memory.set(key, value)
  try {
    if (value === undefined) localStorage.removeItem(KEY + key)
    else localStorage.setItem(KEY + key, JSON.stringify(value))
  } catch { /* same */ }
  listeners.forEach(f => f())
}
export function resetStore(): void { memory.clear(); localStorage.clear() }

const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f) } }

export function useStored<T>(key: string, empty: T): [T, (next: T | ((old: T) => T)) => void] {
  const value = useSyncExternalStore(subscribe, () => read(key, empty))
  const set = useCallback((next: T | ((old: T) => T)) => {
    write(key, typeof next === 'function' ? (next as (old: T) => T)(read(key, empty)) : next)
  }, [key]) // eslint-disable-line
  return [value, set]
}

// --- comments not sent yet -------------------------------------------------
export interface Draft {
  saved: NewComment[]                                        // comments already pinned to a time
  now: { t: number; text: string; words: boolean } | null    // the one being written at a time
  general: string; generalWords: boolean
}
export const EMPTY: Draft = { saved: [], now: null, general: '', generalWords: false }

/** `since` changes with every new version, so a draft never moves to a version it was not written for. */
export const itemKey = (item: Pick<Item, 'id' | 'since'>) => `${item.id}:${item.since}`
export const draftKey = (item: Pick<Item, 'id' | 'since'>) => `draft:${itemKey(item)}`

export function draftComments(d: Draft): NewComment[] {
  const all = [...d.saved]
  if (d.now?.text.trim()) all.push({ t: d.now.t, text: d.now.text.trim(), changes_words: d.now.words })
  if (d.general.trim()) all.push({ t: null, text: d.general.trim(), changes_words: d.generalWords })
  return all
}

// --- which version he has already looked at ---------------------------------
export const openedKey = (item: Pick<Item, 'id' | 'since'>) => `opened:${itemKey(item)}`
export function markOpened(item: Item, versionId: number): void {
  if (read<number | null>(openedKey(item), null) !== versionId) write(openedKey(item), versionId)
}
