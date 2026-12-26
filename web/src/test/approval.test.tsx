import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import { refreshAll } from '../hooks'
import type { DecisionBody, Film, Home, Item, Journey, Loop, Made, Stage } from '../types'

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
let loops: Loop[]
let decisions: Record<string, Stage['decisions']>
let made: Record<string, Made>

const detail = (i: Item): Film => ({
  item: i, script: { id: 90 + i.id, kind: 'script', number: 1, path: 's.json', change_plan: '', checks: [], made_at: 1, script: { lines: [{ id: 1, te: 'Namaste', te_script: 'నమస్తే', en: 'Hello', factual: true, sources: [1], ...extra }], sources: [{ number: 1, title: 'A book', link: 'https://example.com/book', claim: 'It is so.', confidence: 'High' }] } },
  final: i.status === 'final_wait' ? { id: version, kind: 'final', number: 1, path: 'films/1/v1.mp4', change_plan: '', checks: [{ check: 'outro', ok: true, value: 1 }], made_at: 1 } : null,
  versions: [], steps: [], comments: [], events: [], cost: 0, usage: { steps: 0, tokens: 0, five_hour: null, week: null },
})
const NAMES = ['Idea', 'Research', 'Story', 'Script', 'Your yes to the script', 'Characters and places', 'Shots', 'Voice and sound', 'Edit', 'Checks', 'Your yes to the film', 'Ready to post', 'Posted']
const IDS = ['idea', 'research', 'story', 'script', 'yes_script', 'places', 'shots', 'sound', 'edit', 'checks', 'yes_final', 'ready', 'posted']
const journey = (i: Item): Journey => {
  const here = i.status === 'final_wait' ? 'yes_final' : i.status === 'script_wait' ? 'yes_script' : i.status === 'in_reserve' ? 'ready' : 'places', h = IDS.indexOf(here)
  return {
    kind: i.kind, here, sentence: i.status === 'producing' ? 'Approved. Waiting for the picture engine.' : i.status === 'in_reserve' ? 'Ready. Post it by hand.' : `Waiting for you: ${h > 5 ? 'watch the film' : 'read the script'}.`, loops,
    stages: IDS.map((id, k) => ({ id, name: NAMES[k]!, state: k < h ? 'done' : k === h ? (i.status.endsWith('_wait') ? 'waiting' : i.status === 'in_reserve' ? 'ready' : 'next') : 'later', who: ['Someone'], what: `What happens in ${NAMES[k]}.`, started: null, ended: null, from_other: false,
      steps: [], decisions: decisions[id] ?? [], back: loops.filter(l => l.to === id), made: made[id] ?? {} })),
  }
}
const withLine = (i: Item): Item => ({ ...i, journey: (({ here, sentence, stages }) => ({ here, sentence, stages }))(journey(i)) })
const home = (): Home => ({
  waiting: items.filter(i => i.status.endsWith('_wait')).map(withLine), working: items.filter(i => i.status === 'producing').map(withLine), blocked: [], ready: items.filter(i => i.status === 'in_reserve').map(withLine), reserve: { ready: 2, target: 7, warning: true }, warnings: [], next_bulletin: null,
  claude: { paused: false, kind: null, resets_at: null, continues_at: null, five: null, week: null, five_resets: null, week_resets: null },
})

beforeEach(() => {
  items = [base, other]; sent = []; refuse = ''; version = 50; extra = {}; loops = []; decisions = {}; made = {}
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
    if (url === '/api/news') return json({ posts: { today: items.filter(i => i.kind === 'post').map(i => ({ id: i.id, title: i.title, area: 'telangana', status: i.status, state: 'Ready, waiting for accounts', why: '', steps: [], languages: {}, links: [], checks: [], photo: null, can_pull_back: true, needs_you: '', next: '', folder: null })), left_out: [], next_at: 1, note: '' }, bulletin: { id: null }, channels: [], stories: [], feeds: [] })
    const j = /^\/api\/films\/(\d+)\/journey$/.exec(url)
    if (j) return json(journey(items.find(i => i.id === Number(j[1]))!))
    const m = /^\/api\/films\/(\d+)$/.exec(url)
    if (m) return json(detail(items.find(i => i.id === Number(m[1]))!))
    return json({ detail: 'Unknown address.' }, 404)
  }))
})
afterEach(() => { vi.unstubAllGlobals() })

const row = (title: string) => waitFor(() => {
  const li = screen.getAllByRole('heading', { name: new RegExp(title) })[0]!.closest('li')
  if (!li) throw new Error('the list is not on the screen yet')
  return li
})
const poll = () => act(async () => { refreshAll(); await new Promise(r => setTimeout(r, 10)) })

test('the list only opens a film; it can not be approved unseen', async () => {
  const user = userEvent.setup()
  render(<App />)
  const li = await row('The sea king')
  expect(screen.queryByRole('button', { name: /approve/i })).toBeNull()
  expect(within(await row('The iron pillar')).getByRole('link', { name: 'Read script' }).getAttribute('href')).toBe('#/film/2')
  await user.click(within(li).getByRole('link', { name: 'Watch film' }))
  expect(await screen.findByRole('button', { name: 'Approve' })).toBeTruthy()
  expect(sent).toHaveLength(0)
})

test('Approve acts on exactly the version on the screen', async () => {
  const user = userEvent.setup()
  location.hash = '#/film/1'
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Approve' }))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]!.body).toMatchObject({ version_id: 50, decision: 'approve', comments: [] })
})

test('sending back needs a comment', async () => {
  const user = userEvent.setup()
  location.hash = '#/film/2'
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Send back with comments' }))
  expect(screen.getByRole('alert').textContent).toMatch(/at least one comment/)
  expect(sent).toHaveLength(0)
  const box = document.activeElement as HTMLTextAreaElement
  expect(box.tagName).toBe('TEXTAREA')
  await user.type(box, 'Make it shorter')
  await user.click(screen.getByRole('button', { name: 'Send back with 1 comment' }))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]!.body).toEqual({ version_id: 92, decision: 'rework', comments: [{ t: null, text: 'Make it shorter', changes_words: false }], words: '' })
})

test('stopping a film asks once before it sends', async () => {
  const user = userEvent.setup()
  location.hash = '#/film/1'
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Stop this film' }))
  expect(sent).toHaveLength(0)
  await user.click(screen.getByRole('button', { name: 'Keep it' }))
  await user.click(screen.getByRole('button', { name: 'Stop this film' }))
  await user.click(screen.getByRole('button', { name: 'Yes, stop it' }))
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

test('an approved script without steps is counted as waiting to start', async () => {
  items = [{ ...other, status: 'producing' }]
  render(<App />)
  expect(await screen.findByText('1 film approved or planned, waiting to start.')).toBeTruthy()
})

test('a film in work says its step in words, and production shows each film in its column', async () => {
  items = [...items, { ...base, id: 3, title: 'The salt road', status: 'producing', steps_total: 5, steps_done: 1 }]
  render(<App />)
  expect(within(await row('The salt road')).getByRole('img', { name: /^Step 4 of 6: Making, / })).toBeTruthy()
  act(() => { location.hash = '#/production' })
  const column = (name: string) => within(screen.getByRole('region', { name }))
  await screen.findByRole('heading', { level: 1, name: 'Production' })
  expect(column('Your yes to the script').getByText('The iron pillar')).toBeTruthy()
  expect(column('Making').getByText('The salt road')).toBeTruthy()
  expect(column('Your yes to the film').getByText('The sea king')).toBeTruthy()
})

test('the film opens at the stage that needs him, and other stages show what they made', async () => {
  const user = userEvent.setup()
  made = { research: { facts: [{ number: 1, claim: 'The river starts here.', title: 'A map', link: 'https://example.com/map', confidence: 'certain' }] } }
  loops = [{ from: 'yes_script', to: 'script', at: 1000, version: 1, words: '', comments: [{ t: null, text: 'Too slow', status: 'done', change_made: '' }] }]
  decisions = { yes_script: [{ decision: 'approve', at: 1000, words: '', by: 'owner', version: 2 }] }
  location.hash = '#/film/1'
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: 'Your yes to the film' })).toBeTruthy()
  const nav = screen.getByRole('navigation', { name: 'Stages of this film' })
  expect(within(nav).getAllByRole('listitem')).toHaveLength(13)
  expect(within(nav).getByRole('link', { name: /Your yes to the film/ }).getAttribute('aria-current')).toBe('step')
  await user.click(within(nav).getByRole('link', { name: /^Research/ }))
  const h = await screen.findByRole('heading', { level: 2, name: 'Research' })
  expect(document.activeElement).toBe(h)
  expect(screen.getByRole('link', { name: /A map/ }).getAttribute('href')).toBe('https://example.com/map')
  expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()                      // he approves only what he sees
  await user.click(within(nav).getByRole('link', { name: /^Script/ }))
  expect(await screen.findByText('You sent it back here')).toBeTruthy()
  expect(screen.getByText('“Too slow”', { exact: false })).toBeTruthy()
  await user.click(within(nav).getByRole('link', { name: /Your yes to the script/ }))
  expect((await screen.findByText('You approved version 2')).closest('p')!.textContent).toMatch(/1970/)
  await user.click(within(nav).getByRole('link', { name: /^Posted/ }))
  expect(await screen.findByText('What happens in Posted.')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Go to it' }))
  expect(await screen.findByRole('button', { name: 'Approve' })).toBeTruthy()
})

test('on another stage he can not approve; he goes to the film first', async () => {
  const user = userEvent.setup()
  location.hash = '#/film/1/research'
  render(<App />)
  await screen.findByRole('heading', { level: 2, name: 'Research' })
  expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Go to it' }))
  expect(await screen.findByRole('button', { name: 'Approve' })).toBeTruthy()
  expect(sent).toHaveLength(0)
})

test('news is not in the approval list; it is ready in the News Desk and can be pulled back', async () => {
  const user = userEvent.setup()
  items = [{ ...base, kind: 'post', title: 'Rain tonight', status: 'in_reserve' }]
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Nothing needs you now' })).toBeTruthy()
  expect(screen.queryByText('Rain tonight')).toBeNull()
  act(() => { location.hash = '#/news' })
  const li = document.body
  expect(await screen.findAllByText(/Ready, waiting for accounts/)).toBeTruthy()
  expect(screen.queryByText(/approved by you|you approved/i)).toBeNull()
  await user.click(within(li).getByRole('button', { name: 'Pull it back' }))
  expect(sent).toHaveLength(0)
  await user.click(within(li).getByRole('button', { name: 'Yes, pull it back' }))
  await waitFor(() => expect(sent[0]?.url).toBe('/api/films/1/pull_back'))
})

test('a stopped film says why in plain words, and Try again is there only when it can help', async () => {
  const user = userEvent.setup()
  const trouble = { class: 'fix' as const, stopped: true, step: 'looks', reason: '3 different tries did not work.', question: 'Shall the crew try new ways? Press Try again.', can_try_again: true, next_try_at: null, waiting_since: null, told: false }
  items = [{ ...base, status: 'blocked', trouble }]
  location.hash = '#/film/1'
  render(<App />)
  expect(await screen.findByText('3 different tries did not work.')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(sent[0]?.url).toBe('/api/films/1/try_again'))
  act(() => { items = [{ ...base, status: 'producing', trouble: { ...trouble, class: 'wait', stopped: false, reason: 'No card is free on Colab.', question: '', can_try_again: false, next_try_at: Date.now() / 1000 + 3600 } }]; refreshAll() })
  expect(await screen.findByText('No card is free on Colab.')).toBeTruthy()
  expect(screen.getByText(/tries again by itself/)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
})
