import type { DecisionBody, Item, LineEdit, CheckedRow } from './types'

export class ApiError extends Error {}

type Send = (method: 'GET' | 'POST', path: string, body?: unknown) => Promise<unknown>

const http: Send = async (method, path, body) => {
  const form = body instanceof FormData
  let res: Response
  try {
    res = await fetch('/api' + path, {
      method,
      headers: body && !form ? { 'Content-Type': 'application/json' } : undefined,
      body: form ? body : body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError('The studio app is not answering. Check that it is running on this Mac.')
  }
  const data = (await res.json().catch(() => null)) as { detail?: unknown } | null
  if (!res.ok || data === null) {
    throw new ApiError(typeof data?.detail === 'string' ? data.detail : 'Something went wrong in the studio app. Try again.')
  }
  return data
}

const send: Send =
  import.meta.env.VITE_MOCK === '1' ? async (m, p, b) => (await import('./mock')).mock(m, p, b) : http

export const get = <T,>(path: string) => send('GET', path) as Promise<T>
export const post = <T,>(path: string, body?: unknown) => send('POST', path, body) as Promise<T>
export const decide = (id: number, body: DecisionBody) => send('POST', `/films/${id}/decision`, body) as Promise<Item>
export const saveLines = (id: number, version_id: number, lines: LineEdit[]) =>
  send('POST', `/films/${id}/lines`, { version_id, lines }) as Promise<Item>
export const markPosted = (id: number) => send('POST', `/films/${id}/posted`) as Promise<Item>
export const pullBack = (id: number) => send('POST', `/films/${id}/pull_back`) as Promise<Item>
export const checkCalendar = (file: File) => {
  const form = new FormData()
  form.append('file', file)
  return send('POST', '/calendar/check', form) as Promise<{ rows: CheckedRow[] }>
}
export const acceptCalendar = (rows: CheckedRow[]) => send('POST', '/calendar/accept', { rows })
export const clearSample = () => send('POST', '/settings/clear-sample')

export function fileUrl(path: string): string {
  if (/^(\/|https?:|data:|blob:)/.test(path)) return path
  return '/files/' + path.split('/').map(encodeURIComponent).join('/')
}
