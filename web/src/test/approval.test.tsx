import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import { refreshAll } from '../hooks'
import type { DecisionBody, Film, Home, Item } from '../types'

const base: Item = {
  id: 1, kind: 'film', show: 'h', show_name: 'History of India', title: 'The sea king', language: 'te', status: 'final_wait', due: null, since: 1000, sample: true,
  careful: '', blocked_why: '', step: null, steps_done: 0, steps_total: 0, cover: null, video: 'films/1/v1.mp4', seconds: 24,
}
const other: Item = { ...base, id: 2, title: 'The iron pillar', status: 'script_wait', since: 2000, video: null }
let items: Item[]
let sent: { url: string; body: DecisionBody }[]
let refuse: string
let version: number
let extra: object

const detail = (i: Item): Film => ({
  item: i, script: { id: 90 + i.id, kind: 'script', number: 1, path: 's.json', change_plan: '', checks: [], made_at: 1, script: { lines: [{ id: 1, te: 'Namaste', te_script: 'నమస్తే', en: 'Hello', factual: true, sources: [1], ...extra }], sources: [{ number: 1, title: 'A book', link: 'https://example.com/book', claim: 'It is so.', confidence: 'High' }] } },
  final: i.status === 'final_wait' ? { id: version, kind: 'final', number: 1, path: 'films/1/v1.mp4', change_plan: '', checks: [{ check: 'outro', ok: true, value: 1 }], made_at: 1 } : null,
  versions: [], steps: [], comments: [], events: [], cost: 0, usage: { steps: 0, tokens: 0, five_hour: null, week: null },
})
const home = (): Home => ({
  waiting: items.filter(i => i.status.endsWith('_wait')), working: items.filter(i => i.status === 'producing'), blocked: [], ready: [], reserve: { ready: 2, target: 7, warning: true }, warnings: [], next_bulletin: null,
  claude: { paused: false, kind: null, resets_at: null, continues_at: null, five: null, week: null, five_resets: null, week_resets: null },
})

beforeEach(() => {
  items = [base, other]; sent = []; refuse = ''; version = 50; extra = {}
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const json = (x: unknown, status = 200) => new Response(JSON.stringify(x), { status })
    if (init?.method === 'POST') {
      if (refuse) return json({ detail: refuse }, 400)
      sent.push({ url, body: JSON.parse(String(init.body ?? '{}')) as DecisionBody })
      const id = Number(url.split('/')[3])
      items = items.map(i => (i.id === id ? { ...i, status: 'producing' } : i))
      return json(items.find(i => i.id === id))
    }
    if (url === '/api/home') return json(home())
    const m = /^\/api\/films\/(\d+)$/.exec(url)
    if (m) return json(detail(items.find(i => i.id === Number(m[1]))!))
    return json({ detail: 'Unknown address.' }, 404)
  }))
})
afterEach(() => { vi.unstubAllGlobals() })

const row = (title: string) => waitFor(() => {
  const li = screen.getByRole('heading', { name: new RegExp(title) }).closest('li')
  if (!li) throw new Error('the list is not on the screen yet')
  return li
})
const poll = () => act(async () => { refreshAll(); await new Promise(r => setTimeout(r, 10)) })

test('Approve in the list opens an item he has not seen, and sends nothing', async () => {
  const user = userEvent.setup()
  render(<App />)
  await user.click(within(await row('The sea king')).getByRole('button', { name: 'Approve' }))
  expect(location.hash).toBe('#/film/1')
  expect(sent).toHaveLength(0)
})

test('after opening, Approve in the list acts on exactly the version he saw', async () => {
  const user = userEvent.setup()
  location.hash = '#/film/1'
  render(<App />)
  await screen.findByRole('group', { name: 'Your decision' })
  version = 51                                        // a newer one appears that he has not seen
  act(() => { location.hash = '#/tonight' })
  await user.click(within(await row('The sea king')).getByRole('button', { name: 'Approve' }))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]!.body).toMatchObject({ version_id: 50, decision: 'approve', comments: [] })
})

test('rework needs a comment', async () => {
  const user = userEvent.setup()
  render(<App />)
  const li = await row('The iron pillar')
  await user.click(within(li).getByRole('button', { name: 'Rework with my comments' }))
  await user.click(within(li).getByRole('button', { name: 'Send to the crew' }))
  expect(within(li).getByRole('alert').textContent).toMatch(/at least one comment/)
  expect(sent).toHaveLength(0)
  await user.type(within(li).getByRole('textbox'), 'Make it shorter')
  await user.click(within(li).getByRole('button', { name: 'Send to the crew' }))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]!.body).toEqual({ version_id: 92, decision: 'rework', comments: [{ t: null, text: 'Make it shorter', changes_words: false }], words: '' })
})

test('reject asks once before it sends', async () => {
  const user = userEvent.setup()
  render(<App />)
  const li = await row('The sea king')
  await user.click(within(li).getByRole('button', { name: 'Reject' }))
  expect(sent).toHaveLength(0)
  await user.click(within(li).getByRole('button', { name: 'Keep it' }))
  await user.click(within(li).getByRole('button', { name: 'Reject' }))
  await user.click(within(li).getByRole('button', { name: 'Yes, reject it' }))
  await waitFor(() => expect(sent[0]?.body).toMatchObject({ version_id: 50, decision: 'reject' }))
})

test('a comment keeps the time he paused at, and half-written text is sent too', async () => {
  const user = userEvent.setup()
  location.hash = '#/film/1'
  const { container } = render(<App />)
  await screen.findByRole('button', { name: 'Pause and comment here' })
  const video = container.querySelector('video')!
  video.currentTime = 12.34
  await user.click(screen.getByRole('button', { name: 'Pause and comment here' }))
  await user.type(screen.getByLabelText('Comment at 0:12'), 'Make the ship bigger')
  video.currentTime = 20
  await user.click(screen.getByRole('button', { name: 'Keep this comment' }))
  await user.click(screen.getByRole('button', { name: 'Pause and comment here' }))
  await user.type(screen.getByLabelText('Comment at 0:20'), 'Change this line')
  await user.click(screen.getAllByLabelText('This changes the spoken words')[0]!)
  await user.click(screen.getByRole('button', { name: 'Send back with 2 comments' }))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]!.body.comments).toEqual([{ t: 12.3, text: 'Make the ship bigger', changes_words: false }, { t: 20, text: 'Change this line', changes_words: true }])
  expect(location.hash).toBe('#/tonight')
})

test('typing survives polling, leaving the screen, and an error', async () => {
  const user = userEvent.setup()
  location.hash = '#/film/1'
  render(<App />)
  const box = await screen.findByLabelText('About the whole film')
  await user.type(box, 'Music is ')
  items = items.map(i => ({ ...i, steps_done: i.steps_done + 1 }))       // the next answer is different
  await poll()
  expect(document.activeElement).toBe(box)
  await user.type(box, 'too loud')
  act(() => { location.hash = '#/tonight' })
  expect(within(await row('The sea king')).getByText('1 comment not sent yet')).toBeTruthy()
  act(() => { location.hash = '#/film/1' })
  refuse = 'There is a newer version. Look at that one first.'
  await user.click(await screen.findByRole('button', { name: 'Send back with 1 comment' }))
  expect((await screen.findByRole('alert')).textContent).toBe(refuse)
  expect((screen.getByLabelText('About the whole film') as HTMLTextAreaElement).value).toBe('Music is too loud')
})

test('Approve warns when comments were not sent', async () => {
  const user = userEvent.setup()
  location.hash = '#/film/1'
  render(<App />)
  await user.type(await screen.findByLabelText('About the whole film'), 'Too loud')
  await user.click(screen.getByRole('button', { name: 'Approve' }))
  expect(sent).toHaveLength(0)
  await user.click(screen.getByRole('button', { name: 'Approve anyway' }))
  await waitFor(() => expect(sent[0]?.body.decision).toBe('approve'))
})

test('a script line edited by hand is saved before anything can be approved', async () => {
  const user = userEvent.setup()
  location.hash = '#/film/2'
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Edit line 1' }))
  await user.type(screen.getByLabelText('English meaning'), ' there')
  expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Save my edits' }))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]).toEqual({ url: '/api/films/2/lines', body: { version_id: 92, lines: [{ id: 1, te: 'Namaste', te_script: 'నమస్తే', en: 'Hello there' }] } })
})

test('a script shows who speaks, how, and what we see, and older scripts still open', async () => {
  location.hash = '#/film/2'
  items = items.map(i => ({ ...i, careful: 'This is satire.' }))
  extra = { speaker: 'Narrator', feeling: 'Calm', picture: 'A ship at sunset.' }
  const { unmount } = render(<App />)
  expect((await screen.findByText('Narrator')).closest('p')!.textContent).toBe('Narrator, calm')
  expect(screen.getByText('A ship at sunset.')).toBeTruthy()
  expect(screen.getByText('This is satire.', { exact: false })).toBeTruthy()
  unmount()
  extra = {}
  render(<App />)
  expect(await screen.findByText('Namaste')).toBeTruthy()
  expect(document.querySelector('.who, .picture')).toBeNull()
})

test('an approved script without steps says it waits for the picture engine', async () => {
  items = [{ ...other, status: 'producing' }]
  render(<App />)
  expect(await screen.findByText('Approved. Waiting for the picture engine')).toBeTruthy()
  expect(document.querySelector('.bar')).toBeNull()
})
