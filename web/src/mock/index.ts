// A small studio in memory with the same answers as docs/API.md. Used only when VITE_MOCK=1.
// Everything here is invented sample content. The sources and outlets are not real.
import type { CalendarRow, CheckedRow, Crew, DecisionBody, Film, Health, Home, Item, Library, LineEdit, News, Settings, Shows, Version } from '../types'
import { journeyOf } from './journey'
import { wings } from './wings'
import bulletinJpg from './media/bulletin.jpg'
import bulletinMp4 from './media/bulletin.mp4'
import postJpg from './media/post.jpg'
import shipJpg from './media/ship.jpg'
import shipOld from './media/ship_v1.mp4'
import shipNew from './media/ship_v2.mp4'

class MockRefused extends Error {}
const now = () => Date.now() / 1000
const H = 3600
const T0 = now()
const iso = (add: number) => { const d = new Date(); d.setDate(d.getDate() + add); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` }

const item = (x: Partial<Item> & Pick<Item, 'id' | 'title' | 'status'>): Item => ({
  kind: 'film', show: 'history', show_name: 'History of India', language: 'te', due: iso(3), since: T0 - 5 * H, sample: true, careful: '', blocked_why: '',
  step: null, steps_done: 0, steps_total: 0, cover: null, video: null, seconds: null, ...x,
})

const lines = [
  { id: 1, te: 'Samudram meeda oka raju yuddham gelichadu.', te_script: 'సముద్రం మీద ఒక రాజు యుద్ధం గెలిచాడు.', en: 'A king won a war on the sea.', factual: false, sources: [] },
  { id: 2, te: 'Veyyi iravai aidava samvatsaram. Rajendra Chola oodalu bayaluderayi.', te_script: 'వెయ్యి ఇరవై ఐదవ సంవత్సరం. రాజేంద్ర చోళుడి ఓడలు బయలుదేరాయి.', en: 'The year is 1025. The ships of Rajendra Chola set out.', factual: true, sources: [1, 2] },
  { id: 3, te: 'Vaallu daatindi nadi kaadu, mottham samudram.', te_script: 'వాళ్ళు దాటింది నది కాదు, మొత్తం సముద్రం.', en: 'What they crossed was not a river but a whole sea.', factual: false, sources: [] },
  { id: 4, te: 'Vaallu cherindi Srivijaya rajyam.', te_script: 'వాళ్ళు చేరింది శ్రీవిజయ రాజ్యం.', en: 'They reached the kingdom of Srivijaya.', factual: true, sources: [1, 3] },
  { id: 5, te: 'Ee katha inka oka raati goda meeda undi.', te_script: 'ఈ కథ ఇంకా ఒక రాతి గోడ మీద ఉంది.', en: 'This story is still on a stone wall.', factual: true, sources: [2] },
  { id: 6, te: 'Mari manam enduku marchipoyam?', te_script: 'మరి మనం ఎందుకు మర్చిపోయాం?', en: 'So why did we forget it?', factual: false, sources: [] },
]
const sources = [
  { number: 1, title: 'Sample source: a book on the Chola navy', link: 'https://example.com/chola-navy', claim: 'The expedition left in 1025.', confidence: 'High' },
  { number: 2, title: 'Sample source: temple inscription', link: 'https://example.com/inscription', claim: 'The wall in Thanjavur lists the places that were reached.', confidence: 'High' },
  { number: 3, title: 'Sample source: a paper on Srivijaya', link: 'https://example.com/srivijaya', claim: 'Srivijaya was the main target.', confidence: 'Medium, historians debate the details' },
]
const potta = [
  { id: 1, te: 'Ee line enduku kadalatledu?', te_script: 'ఈ లైన్ ఎందుకు కదలట్లేదు?', en: 'Why is this queue not moving?', factual: false, sources: [] },
  { id: 2, te: 'Munduvaadu kooda ade adugutunnadu.', te_script: 'ముందువాడు కూడా అదే అడుగుతున్నాడు.', en: 'The man in front is asking the same thing.', factual: false, sources: [] },
  { id: 3, te: 'Counter daggara evaru leru.', te_script: 'కౌంటర్ దగ్గర ఎవరూ లేరు.', en: 'There is nobody at the counter.', factual: false, sources: [] },
  { id: 4, te: 'Mari manam evari kosam nilchunnam?', te_script: 'మరి మనం ఎవరి కోసం నిల్చున్నాం?', en: 'Then who are we standing here for?', factual: false, sources: [] },
]
// The newer writing room also says who speaks, how, and what we see. The older script above has none of it.
const seen = (ls: typeof potta, speaker: string[], feeling: string[], picture: string[]) => ls.map((l, i) => ({ ...l, speaker: speaker[i]!, feeling: feeling[i]!, picture: picture[i]! }))
const queue = seen(potta, ['POTTA MAN', 'A man in the queue', 'POTTA MAN', 'POTTA MAN'], ['Curious', 'Tired', 'Surprised', 'Quiet, innocent'],
  ['A long queue in a small office. POTTA MAN looks around the man in front of him. The camera is low.', 'The man in front turns his head slowly. He holds an old form.', 'The camera moves past everyone to the counter. The chair behind it is empty.', 'Close on POTTA MAN. Behind him the whole queue looks at the empty chair.'])
const checks = [['length', '24.0 s'], ['size and frame rate', '1080x1920 at 30'], ['no missing frames', '720 frames'], ['no black frames', 0], ['no frozen picture', 0], ['loudness', '-14.1 LUFS, peak -1.2 dB'], ['outro', 'difference 1.8'], ['studio mark', 'visible by 21']]
  .map(([check, value]) => ({ check: String(check), ok: true, value: value! }))

let nextId = 100
const script = (id: number, number: number, ls: Version['script'] extends infer S ? S extends { lines: infer L } ? L : never : never, src: typeof sources, change_plan = '', made = T0 - 5 * H): Version =>
  ({ id, kind: 'script', number, path: `films/x/script_v${number}.json`, change_plan, checks: [], made_at: made, script: { lines: ls, sources: src } })
const final = (id: number, number: number, path: string, change_plan = '', made = T0 - 9 * H): Version =>
  ({ id, kind: 'final', number, path, change_plan, checks: path.includes('post') ? [{ check: 'two sources', ok: true, value: 3 }, { check: 'picture rights', ok: true, value: 'own drawing' }] : checks, made_at: made })
const steps = (names: [string, string, 'agent' | 'work'][], done: number, round = 1): Film['steps'] =>
  names.map(([name, agent, kind], i) => ({ name, agent, kind, round, error: '', status: i < done ? 'done' : i === done ? 'running' : 'queued', started: i <= done ? T0 - 8 * H + i * 700 : null, ended: i < done ? T0 - 8 * H + i * 700 + 420 : null }))
const PRODUCTION: [string, string, 'agent' | 'work'][] = [['voice', 'Dubbing Artist', 'work'], ['shots', 'Animation Director', 'work'], ['edit', 'Editor', 'work'], ['checks', 'Script Supervisor', 'work'], ['score', 'Script Supervisor', 'agent']]
const WRITING: [string, string, 'agent' | 'work'][] = [['research', 'Researcher', 'agent'], ['ideas', 'Story Writer', 'agent'], ['script', 'Dialogue Writer', 'agent'], ['check', 'Script Supervisor', 'agent']]

const film = (i: Item, versions: Version[], more: Partial<Film> = {}): Film => ({
  item: i, versions, script: versions.find(v => v.kind === 'script') ?? null, final: versions.find(v => v.kind === 'final') ?? null, steps: [], comments: [],
  events: [{ at: i.since, what: i.status.replaceAll('_', ' ') }, { at: i.since - 6 * H, what: 'writing' }, { at: i.since - 9 * H, what: 'planned' }], cost: 0,
  usage: { steps: 3, tokens: 48200, five_hour: 0.06, week: 0.009 }, ...more,
})
const nine = `${iso(new Date().getHours() < 21 ? 0 : 1)} 21:00`
const films: Film[] = [
  film(item({ id: 1, kind: 'post', show: 'news', show_name: 'News Desk', title: 'Rain on the coast tonight, sample story', status: 'in_reserve', since: T0 - 0.7 * H, due: null, cover: postJpg }), [final(11, 1, postJpg, '', T0 - 0.7 * H)], { usage: { steps: 1, tokens: 6100, five_hour: 0.008, week: 0.001 } }),
  film(item({ id: 2, kind: 'bulletin', show: 'news', show_name: 'News Desk', title: '9 pm bulletin', status: 'in_reserve', since: T0 - 0.4 * H, due: nine, cover: bulletinJpg, video: bulletinMp4, seconds: 20 }), [final(21, 1, bulletinMp4, '', T0 - 0.4 * H), script(20, 1, potta, [])], { steps: steps(PRODUCTION, 5) }),
  film(item({ id: 3, title: 'The king who crossed the sea', status: 'final_wait', since: T0 - 30 * H, due: iso(2), cover: shipJpg, video: shipNew, seconds: 24 }),
    [final(33, 2, shipNew, 'The ship in the third shot is bigger. Voice, music and all other shots stay the same.', T0 - 30 * H), final(32, 1, shipOld, '', T0 - 52 * H), script(31, 1, lines, sources)],
    { steps: [...steps(WRITING, 4), ...steps(PRODUCTION, 5), ...steps(PRODUCTION, 5, 2)], comments: [{ id: 1, version_id: 32, t: 12, text: 'Make the ship bigger', status: 'done', change_made: 'Shot 3 was made again' }], usage: { steps: 7, tokens: 131000, five_hour: 0.14, week: 0.02 } }),
  film(item({ id: 4, title: 'Why did we forget the Chola navy?', status: 'script_wait', since: T0 - 26 * H, due: iso(4) }), [script(41, 1, lines, sources)], { steps: steps(WRITING, 4) }),
  film(item({ id: 5, show: 'potta', show_name: 'POTTA MAN', title: 'POTTA MAN and the queue that never moves', status: 'script_wait', since: T0 - 4 * H, due: iso(6), careful: 'Satire. Check that it laughs at the system and not at people.' }),
    [script(52, 2, queue, [], 'The last line is new. The first three lines are the same.'), script(51, 1, [...potta.slice(0, 3), { ...potta[3]!, te: 'Sare, repu vaddam.', te_script: 'సరే, రేపు వద్దాం.', en: 'Fine, let us come tomorrow.' }], [], '', T0 - 20 * H)], { steps: steps(WRITING, 4), comments: [{ id: 2, version_id: 51, t: null, text: 'The ending is too soft', status: 'done', change_made: '' }] }),
  film(item({ id: 6, title: 'The iron pillar that does not rust', status: 'producing', step: 'shots', steps_done: 1, steps_total: 5, due: iso(5) }), [script(61, 1, lines.slice(0, 4), sources)], { steps: [...steps(WRITING, 4), ...steps(PRODUCTION, 1)] }),
  film(item({ id: 7, title: 'A library that burned for months', status: 'writing', step: 'ideas', steps_done: 1, steps_total: 4, due: iso(7) }), [], { steps: steps(WRITING, 1) }),
  film(item({ id: 12, title: 'The post that ran on horses', status: 'producing', due: iso(9) }), [script(121, 1, lines, sources)], { steps: steps(WRITING, 4) }),
  film(item({ id: 8, title: 'The city under the sand', status: 'blocked', blocked_why: 'Two sources give different dates, and no third source was found.', due: iso(8) }), [], { steps: steps(WRITING, 1).map((s, i) => (i === 1 ? { ...s, status: 'failed' as const, error: 'No third source was found' } : s)) }),
  film(item({ id: 9, title: 'The first zero', status: 'in_reserve', due: iso(1), cover: shipJpg, video: shipNew, seconds: 24 }), [final(91, 1, shipNew)], { steps: steps(PRODUCTION, 5) }),
  film(item({ id: 10, title: 'The first zero', language: 'en', status: 'in_reserve', due: iso(1), cover: shipJpg, video: shipNew, seconds: 24 }), [final(92, 1, shipNew)], { steps: steps(PRODUCTION, 5) }),
]
films.push(
  film(item({ id: 13, kind: 'post', show: 'news', show_name: 'News Desk', title: 'A new metro line opens, sample story', status: 'writing', due: null, step: 'write' }), []),
  film(item({ id: 14, kind: 'post', show: 'news', show_name: 'News Desk', title: 'A school wins a science prize, sample story', status: 'script_wait', due: null, since: T0 - H }), [script(141, 1, potta.slice(0, 2), [])]),
)
let sample = true
let paused = false
const rows: CalendarRow[] = films.filter(f => f.item.kind === 'film' && f.item.id !== 10).map(f => ({ id: f.item.id, date: String(f.item.due), show: f.item.show, show_name: f.item.show_name, topic: f.item.title, languages: 'Telugu+English', platforms: 'Instagram+YouTube', notes: '', sample: true, item: f.item }))
rows.push(...[[10, 'The bridge built without cement'], [12, 'A post office on a lake'], [13, ''], [16, 'The map that was wrong for a century'], [20, 'The king who counted elephants']].map(([d, topic], i) => ({ id: 200 + i, date: iso(Number(d)), show: 'history', show_name: 'History of India', topic: String(topic), languages: 'Telugu+English', platforms: 'Instagram+YouTube', notes: '', sample: true, item: null })))

const shows: Shows = {
  packs: [['explainers', 'Explainers', 'ready', '30 to 60 seconds'], ['potta_man', 'POTTA MAN', 'setup_needed', '30 to 60 seconds'], ['sitcom', 'Family sitcoms', 'planned', '30 to 60 seconds'], ['animals', 'Animal stories', 'planned', '30 to 60 seconds'], ['robots', 'Robot colony', 'planned', '30 to 60 seconds'], ['movie_reviews', 'Movie reviews', 'planned', '30 to 60 seconds'], ['news', 'News Desk', 'planned', 'Posts and five-minute bulletins'], ['podcasts', 'Podcasts', 'planned', ''], ['restoration', 'Old films to 4K', 'coming_soon', '']]
    .map(([id, name, status, length]) => ({ id: id!, name: name!, status: status as Shows['packs'][number]['status'], length: length! })),
  shows: [{ id: 'history', name: 'History of India', format: 'explainers', sample: true }, { id: 'potta', name: 'POTTA MAN', format: 'potta_man', sample: true }],
}
const library: Library = { groups: [
  { name: 'Brand', items: [{ name: 'Wordmark', path: '/wordmark.svg', kind: 'image', note: 'Sample' }, { name: 'App icon', path: '/icon.svg', kind: 'image', note: 'Sample' }] },
  { name: '3D kit', items: [{ name: 'Trading ship', path: 'kit/ship.glb', kind: 'model', note: 'Sample, free to use' }, { name: 'Stone wall', path: 'kit/wall.glb', kind: 'model', note: 'Sample, free to use' }, { name: 'Ship at sunset', path: shipJpg, kind: 'image', note: 'Sample picture' }] },
  { name: 'Sounds', items: [{ name: 'Sea, calm', path: 'kit/sea.wav', kind: 'sound', note: 'Sample' }, { name: 'Shot test', path: shipNew, kind: 'video', note: 'Sample' }] },
  { name: 'Voices', items: [] }] }
const src = (n: string, title: string, h: number, official = false) => ({ outlet: `Sample ${n}`, title, link: 'https://example.com/story', at: T0 - h * H, official })
const news = (): News => {
  const n = new Date(); n.setMinutes(0, 0, 0); n.setHours(n.getHours() < 9 ? 9 : n.getHours() < 21 ? 21 : 33)
  const next = +n / 1000
  return {
    clock: { next, script_by: next - H, final_by: next - 300 }, drafts: films.map(f => f.item).filter(i => i.kind !== 'film' && i.status === 'final_wait'),
    stories: [
      { id: 1, title: 'Sample: rain expected on the coast tonight', area: 'Andhra Pradesh', status: 'verified', updated: T0 - H, sources: [src('weather office', 'Rain warning for coastal districts', 3, true), src('paper one', 'Heavy rain likely tonight', 2), src('paper two', 'Coast prepares for rain', 1)] },
      { id: 2, title: 'Sample: a new metro line opens to the public', area: 'Telangana', status: 'verified', updated: T0 - 2 * H, sources: [src('paper one', 'Metro line opens', 4), src('paper three', 'First trains run on the new line', 3)] },
      { id: 3, title: 'Sample: a school wins a science prize', area: 'India', status: 'watching', updated: T0 - 2 * H, sources: [src('paper two', 'School wins prize', 2)] },
      { id: 4, title: 'Sample: a claim about a road closure', area: 'Telangana', status: 'blocked', updated: T0 - 5 * H, sources: [src('paper three', 'Road may close', 6)] },
      { id: 5, title: 'Sample: two countries sign a trade agreement', area: 'World', status: 'published', updated: T0 - 7 * H, sources: [src('ministry', 'Agreement signed', 9, true), src('paper one', 'Trade deal signed', 8)] }],
    feeds: [{ outlet: 'Sample weather office', address: 'https://example.com/a.xml', group: 'Official', works: true, checked: T0 - 600, note: '' }, { outlet: 'Sample paper one', address: 'https://example.com/b.xml', group: 'Telugu', works: true, checked: T0 - 600, note: '' }, { outlet: 'Sample paper four', address: 'https://example.com/c.xml', group: 'National and world', works: false, checked: T0 - 600, note: 'The address did not answer.' }],
  }
}
const agent = (name: string, job: string, never = '', recent: Crew['rooms'][number]['agents'][number]['recent'] = []) => ({ name, job, delivers: 'Sample text. The real one comes from the crew files.', never, reviewed_by: 'Director', model: 'heavy', recent })
const crew: Crew = { rooms: [
  { name: 'Direction', agents: [agent('Director', 'Holds the vision, briefs every craft, approves or returns their work.', 'praise weak work to keep the line moving', [{ film_id: 3, title: 'The king who crossed the sea', step: 'score', at: T0 - 31 * H }]), agent('Producer', 'Money, scope and risk.'), agent('First Assistant Director', 'Schedule and dependencies.')] },
  { name: 'Writing', agents: ['Researcher', 'Story Writer', 'Screenplay Writer', 'Dialogue Writer', 'Lyricist'].map(n => agent(n, 'Sample description of the job.')) },
  { name: 'Fact check', agents: [agent('Script Supervisor', 'Checks every line against its source.')] },
  { name: 'Picture', agents: ['Cinematographer', 'Lighting Designer', 'Production Designer', 'Costume Designer', 'Makeup Artist', 'Choreographer', 'Action Director', 'VFX Supervisor', 'Animation Director'].map(n => agent(n, 'Sample description of the job.')) },
  { name: 'Sound and edit', agents: ['Casting Director', 'Dubbing Artist', 'Music Director', 'Sound Designer', 'Editor', 'Colourist'].map(n => agent(n, 'Sample description of the job.')) }] }

const checkRows = (rs: Omit<CheckedRow, 'problems'>[]): CheckedRow[] => rs.map((r, i) => {
  const problems: string[] = []
  if (!/^\d{4}-\d\d-\d\d$/.test(r.date)) problems.push('Write the date like 2027-01-15.')
  else if (r.date < iso(0)) problems.push('This date is in the past.')
  if (rs.findIndex(x => x.date === r.date) < i) problems.push('Another film is already planned on this date.')
  if (r.show === 'POTTA MAN') problems.push('This show is not set up yet.')
  else if (!shows.shows.some(s => s.name === r.show)) problems.push(`There is no show called ${r.show || '(empty)'}.`)
  return { ...r, problems }
})
function parse(text: string): string[][] {
  return text.trim().split(/\r?\n/).map(l => [...l.matchAll(/("(?:[^"]|"")*"|[^,]*)(?:,|$)/g)].slice(0, 6).map(m => m[1]!.replace(/^"|"$/g, '').replaceAll('""', '"')))
}

function home(): Home {
  const is = (...s: string[]) => films.filter(f => s.includes(f.item.status)).map(f => ({ ...f.item, journey: (({ here, sentence, stages }) => ({ here, sentence, stages }))(journeyOf(f)) }))
  const order = (a: Item, b: Item) => Number(a.kind === 'film') - Number(b.kind === 'film') || a.since - b.since
  return {
    waiting: is('script_wait', 'final_wait').sort(order), working: is('planned', 'writing', 'producing'), blocked: is('blocked'), ready: is('in_reserve'),
    reserve: { ready: sample ? 4 : 0, target: 7, warning: false }, warnings: [],
    claude: { paused, kind: paused ? 'five_hour' : null, resets_at: paused ? T0 + 2 * H : null, continues_at: paused ? T0 + 2 * H + 120 : null, five: paused ? 1 : 0.42, week: 0.31, five_resets: T0 + 2 * H, week_resets: T0 + 80 * H },
    next_bulletin: films[1] ? { due: nine, status: films[1].item.status } : null,
  }
}
const health: Health = { checks: [{ name: 'Claude Code', ok: true, value: 'installed', help: '' }, { name: 'Video tools (ffmpeg)', ok: true, value: 'installed', help: '' }, { name: '3D (Blender)', ok: null, value: 'not installed', help: 'Needed for the 3D films.' }, { name: 'Free disk space', ok: false, value: '22 GB', help: 'Less than 30 GB is left.' }, { name: 'Daily backup', ok: true, value: 'last night', help: '' }] }
const settings = (): Settings => ({ limits: { film_limit_usd: 5, reserve_target: 7, reserve_warning: 3, parallel_films: 3, film_seconds: [30, 60], loudness_lufs: -14 }, prices: { services: {} }, backups: [{ name: 'a', at: T0 - 20 * H, mb: 42 }, { name: 'b', at: T0 - 44 * H, mb: 41 }], sample, start_at_login: true, data_folder: '/sample/luxe-video-os/data' })

function change(f: Film, part: Partial<Item>) { f.item = { ...f.item, since: now(), ...part }; rows.forEach(r => { if (r.item?.id === f.item.id) r.item = f.item }) }

/** For screenshots and tests: shows the Claude pause, or an empty studio. */
export function setMock(x: { paused?: boolean; empty?: boolean }) { if (x.paused !== undefined) paused = x.paused; if (x.empty) films.length = 0 }

export async function mock(method: string, path: string, body?: unknown): Promise<unknown> {
  if (typeof location !== 'undefined') paused = paused || location.search.includes('paused')
  await new Promise(r => setTimeout(r, 30))
  return structuredClone(await answer(method, path, body))
}
async function answer(method: string, path: string, body?: unknown): Promise<unknown> {
  const other = wings(method, path, body)
  if (other !== undefined) return other
  const m = /^\/films\/(\d+)(?:\/(\w+))?$/.exec(path)
  if (m) {
    const f = films.find(x => x.item.id === Number(m[1]))
    if (!f) throw new MockRefused('There is no such item.')
    if (!m[2]) return f
    if (m[2] === 'journey') return journeyOf(f)
    if (m[2] === 'pull_back') { change(f, { status: 'rejected' }); return f.item }
    if (m[2] === 'posted') { change(f, { status: 'released' }); return f.item }
    if (m[2] === 'lines') {
      const b = body as { lines: LineEdit[] }, old = f.script!
      const v = script(nextId++, old.number + 1, old.script!.lines.map(l => ({ ...l, ...b.lines.find(e => e.id === l.id) })), old.script!.sources as typeof sources, `You changed line ${b.lines.map(l => l.id).join(', ')}.`, now())
      f.versions.unshift(v); f.script = v; change(f, {}); return f.item
    }
    const b = body as DecisionBody
    const v = f.item.status === 'script_wait' ? f.script : f.final
    if (!f.item.status.endsWith('_wait')) throw new MockRefused('This item is not waiting for you any more.')
    if (v?.id !== b.version_id) throw new MockRefused('There is a newer version. Look at that one first.')
    if (b.decision === 'rework' && !b.comments.length) throw new MockRefused('Write at least one comment, so the crew knows what to change.')
    b.comments.forEach(c => f.comments.push({ id: nextId++, version_id: b.version_id, t: c.t, text: c.text, status: 'open', change_made: '' }))
    const wasScript = f.item.status === 'script_wait'
    change(f, b.decision === 'reject' ? { status: 'rejected' } : b.decision === 'rework' ? { status: wasScript ? 'writing' : 'producing', step: wasScript ? 'script' : 'shots', steps_total: 5, steps_done: 1 }
      : wasScript ? { status: 'producing', step: 'voice', steps_total: 5, steps_done: 0 } : { status: 'in_reserve' })
    return f.item
  }
  switch (`${method} ${path}`) {
    case 'GET /home': return home()
    case 'GET /calendar': return { rows }
    case 'POST /calendar/check': {
      const file = (body as FormData).get('file') as File
      const [head = [], ...rest] = parse(await file.text())
      return { rows: checkRows(rest.map(r => Object.fromEntries(['date', 'show', 'topic', 'language', 'platforms', 'notes'].map(k => [k, r[head.indexOf(k)] ?? ''])) as unknown as CheckedRow)) }
    }
    case 'POST /calendar/accept': {
      const rs = (body as { rows: CheckedRow[] }).rows
      if (checkRows(rs).some(r => r.problems.length)) throw new MockRefused('Some rows still have problems. Fix or remove them first.')
      rs.forEach(r => rows.push({ id: nextId++, date: r.date, show: 'history', show_name: r.show, topic: r.topic, languages: r.language, platforms: r.platforms, notes: r.notes, sample: true, item: null }))
      return { accepted: rs.length }
    }
    case 'GET /shows': return shows
    case 'GET /library': return library
    case 'GET /news': return news()
    case 'GET /crew': return crew
    case 'GET /health': return health
    case 'GET /settings': return settings()
    case 'POST /settings/clear-sample': films.length = 0; rows.length = 0; sample = false; return { ok: true }
  }
  throw new MockRefused('Unknown address.')
}
