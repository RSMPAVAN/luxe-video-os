import type { Item, Status, When } from './types'

export function toDate(w: When): Date | null {
  if (w === null || w === undefined || w === '') return null
  if (typeof w === 'number') return new Date(w * 1000)
  const only = /^(\d{4})-(\d{2})-(\d{2})$/.exec(w)
  if (only) return new Date(+only[1]!, +only[2]! - 1, +only[3]!)
  const d = new Date(w.replace(' ', 'T'))
  return isNaN(+d) ? null : d
}
const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
export const dayName = (d: Date) => DAYS[d.getDay()]!
export const monthName = (d: Date) => MONTHS[d.getMonth()]!
export const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

export function clock(d: Date): string {
  const h = d.getHours() % 12 || 12
  return `${h}:${String(d.getMinutes()).padStart(2, '0')}\u00a0${d.getHours() < 12 ? 'am' : 'pm'}`
}
/** "today", "tomorrow", "Sunday", or "15 January". */
export function day(d: Date, now = new Date()): string {
  const gap = Math.round((+new Date(d.getFullYear(), d.getMonth(), d.getDate()) - +new Date(now.getFullYear(), now.getMonth(), now.getDate())) / 864e5)
  if (gap === 0) return 'today'
  if (gap === 1) return 'tomorrow'
  if (gap === -1) return 'yesterday'
  if (gap > 1 && gap < 7) return dayName(d)
  return `${d.getDate()} ${monthName(d)}${d.getFullYear() === now.getFullYear() ? '' : ' ' + d.getFullYear()}`
}
/** For narrow columns: "today", "Sunday", "2 Jan". */
export function shortDay(w: When): string {
  const d = toDate(w)
  return d ? day(d).replace(/^(\d+ \w{3})\w*( \d{4})?$/, '$1') : ''
}
export function when(w: When): string {
  const d = toDate(w)
  if (!d) return ''
  if (typeof w === 'string' && w.length <= 10) return day(d)
  const which = day(d)
  return which === 'today' ? clock(d) : `${clock(d)} ${which}`
}
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`
export const count = plural

export function span(seconds: number): string {
  const m = Math.round(seconds / 60)
  if (m < 1) return 'less than a minute'
  if (m < 60) return plural(m, 'minute')
  const h = Math.floor(m / 60)
  if (h < 24) return plural(h, 'hour') + (h < 6 && m % 60 ? ` ${plural(m % 60, 'minute')}` : '')
  return plural(Math.floor(h / 24), 'day')
}
export function mmss(t: number): string {
  const s = Math.max(0, Math.floor(t))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}
export const words = (s: string) => { const t = s.replaceAll('_', ' ').trim(); return t.charAt(0).toUpperCase() + t.slice(1) }
export const percent = (x: number) => (x > 0 && x < 0.01 ? 'less than 1%' : `${Math.round(x * 100)}%`)
export const language = (l: string) => (l === 'te' ? 'Telugu' : l === 'en' ? 'English' : l)

const STATUS: Record<Status, string> = {
  planned: 'Planned', idea_wait: 'Idea waiting for you', writing: 'Being written', script_wait: 'Script waiting for you',
  producing: 'In production', final_wait: 'Waiting for you', approved: 'Approved', in_reserve: 'Ready to post',
  released: 'Posted', rejected: 'Rejected', expired: 'Expired', blocked: 'Blocked',
}
export const statusText = (s: Status) => STATUS[s] ?? words(s)
/** Approved, but no step exists yet to make the pictures. */
export const waitsForPictures = (i: Item) => i.status === 'producing' && i.steps_total === 0
export const itemStatus = (i: Item) => (waitsForPictures(i) ? 'Approved. Waiting for the picture engine' : statusText(i.status))
export const isNews = (i: Pick<Item, 'kind'>) => i.kind !== 'film'
export const isWaiting = (s: Status) => s.endsWith('_wait')

export const kindWord = (i: Item) => (i.kind === 'post' ? 'News post' : i.kind === 'bulletin' ? 'Bulletin' : 'Film')
/** "Script for a History of India film, in Telugu" */
export function describe(i: Item): string {
  const lang = language(i.language)
  if (i.status === 'script_wait') return i.kind === 'bulletin' ? `Bulletin script in ${lang}` : `Script for ${i.show_name}, in ${lang}`
  if (i.kind === 'post') return `News post in ${lang}`
  if (i.kind === 'bulletin') return `Finished bulletin in ${lang}`
  return `${i.status === 'final_wait' ? 'Finished film' : 'Film'} for ${i.show_name}, in ${lang}`
}
export const isPicture = (path: string) => /\.(png|jpe?g|svg|webp)(\?|$)/i.test(path) || path.startsWith('data:image')
