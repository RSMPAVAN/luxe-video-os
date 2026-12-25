// Sample journeys, shaped like the answer of GET /api/films/{id}/journey.
import type { Check, Decision, Film, Journey, Loop, Made, Stage, StageState } from '../types'
import shipJpg from './media/ship.jpg'

type Row = [id: string, name: string, who: string, what: string]
const FILM: Row[] = [
  ['idea', 'Idea', 'You', 'You choose the show, the topic and the date in the calendar.'],
  ['research', 'Research', 'Researcher', 'The Researcher searches the web, opens the pages and keeps only facts with a source.'],
  ['story', 'Story', 'Story Writer', 'The Story Writer thinks of different ideas and picks the strongest one.'],
  ['script', 'Script', 'Dialogue Writer', 'The Dialogue Writer writes every line. The Script Supervisor checks it.'],
  ['yes_script', 'Your yes to the script', 'You', 'You read the script. Nothing is filmed before you approve it.'],
  ['places', 'Characters and places', 'Production Designer', 'The crew makes a picture of every character and place, so they look the same in each shot.'],
  ['shots', 'Shots', 'Animation Director', 'The crew makes each shot of the film.'],
  ['sound', 'Voice and sound', 'Dubbing Artist', 'The crew makes the voices, the music and the sounds.'],
  ['edit', 'Edit', 'Editor', 'The Editor joins the shots, the voices and the sound into one film.'],
  ['checks', 'Checks', 'Script Supervisor', 'The finished film is measured: length, sound level, studio mark and ending.'],
  ['yes_final', 'Your yes to the film', 'You', 'You watch the film. Nothing goes out before you approve it.'],
  ['ready', 'Ready to post', 'You', 'The film waits in the release folder. You post it by hand.'],
  ['posted', 'Posted', 'You', 'The film is out.'],
]
const NEWS: Row[] = [
  ['found', 'Found', 'News Editor', 'The desk collects reports about the same story.'],
  ['checked', 'Checked', 'Verifier', 'The Verifier compares the reports. A story needs two independent sources, or one official one.'],
  ['written', 'Written', 'Telugu News Writer', 'The story is written in Telugu, Hindi and English. The Standards Editor reads it and looks for a reason to stop it.'],
  ['designed', 'Designed', 'Visual Editor', 'The picture or video is made and checked.'],
  ['ready', 'Ready to post', 'You', 'It waits in the release folder. You post it by hand, or pull it back.'],
  ['posted', 'Posted', 'You', 'The story is out.'],
]
const DOING: Record<string, [string, string]> = {
  research: ['research', 'looking for facts and opening the sources'], ideas: ['story', 'writing different ideas and choosing one'], script: ['script', 'writing the script'], check: ['script', 'checking every line of the script'],
  places: ['places', 'making pictures of the places'], shots: ['shots', 'making the shots'], voice: ['sound', 'making the voices'], edit: ['edit', 'joining everything into one film'], checks: ['checks', 'measuring the finished film'],
  verify: ['checked', 'comparing the reports'], write: ['written', 'writing the words'], standards: ['written', 'reading the words and looking for a reason to stop them'], picture: ['designed', 'making the picture'],
}
const NONE: Check[] = []
const facts = ([['The expedition left in 1025.', 'Sample source: a book on the Chola navy', 'chola-navy', 'certain'], ['The wall in Thanjavur lists the places that were reached.', 'Sample source: temple inscription', 'inscription', 'certain'], ['Srivijaya was the main target.', 'Sample source: a paper on Srivijaya', 'srivijaya', 'debated']] as [string, string, string, string][])
  .map(([claim, title, link, confidence], i) => ({ number: i + 1, claim, title, link: `https://example.com/${link}`, confidence }))
const ideas = [['A king won a war on the sea. Why did we forget it?', 'We follow one ship from the harbour to a far kingdom, and end at the wall that still tells the story.', 'The question stays open until the last line.', 'Too many names. Keep only one king and one kingdom.', true],
  ['This wall is a thousand years old, and it is a travel diary.', 'We start at the wall and read one place name after another.', 'Every name is a small surprise.', 'It can feel like a lesson.', false], ['One sailor, one storm, one empire.', 'An unknown sailor tells the journey in his own words.', 'It is personal.', 'We have no source for a real sailor, so it would be invented.', false]]
  .map(([hook, story, why_it_holds, risk, picked]) => ({ hook, story, why_it_holds, risk, picked }) as NonNullable<Made['ideas']>[number])

export function journeyOf(f: Film): Journey {
  const { item } = f, news = item.kind !== 'film', table = news ? NEWS : FILM
  const st = item.status, T = item.since
  const doing = item.step && DOING[item.step]
  const failed = f.steps.find(s => s.status === 'failed')
  const [here, state]: [string, StageState] = st === 'script_wait' ? [news ? 'written' : 'yes_script', 'waiting'] : st === 'final_wait' ? [news ? 'ready' : 'yes_final', 'waiting']
    : st === 'in_reserve' ? ['ready', 'ready'] : st === 'released' ? ['posted', 'done'] : st === 'rejected' ? [news ? 'ready' : 'yes_script', 'ended']
    : st === 'blocked' ? [failed ? DOING[failed.name]?.[0] ?? 'research' : 'places', 'blocked'] : doing ? [doing[0], 'now'] : st === 'planned' ? ['idea', 'done'] : ['places', 'next']
  const agent = f.steps.find(s => s.status === 'running')?.agent ?? table.find(r => r[0] === here)![2]
  const sentence = state === 'now' && doing ? `${agent} is ${doing[1]}.` : st === 'script_wait' ? (news ? 'Waiting for you: it did not pass the news checks by itself.' : 'Waiting for you: read the script.') : st === 'final_wait' ? 'Waiting for you: watch the film.'
    : st === 'in_reserve' ? (news ? 'Checked automatically. Ready to post by hand.' : 'Ready. Post it by hand.') : st === 'released' ? 'Posted.' : st === 'rejected' ? (news ? 'Ended. You pulled it back.' : 'You rejected it.')
    : st === 'blocked' ? `Stopped. ${item.blocked_why}` : st === 'planned' ? 'Planned. Work has not started.' : 'Approved. Waiting for the picture engine.'
  const h = table.findIndex(r => r[0] === here)
  const loops: Loop[] = f.versions.filter(v => f.comments.some(c => c.version_id === v.id)).map(v => ({
    from: v.kind === 'script' ? 'yes_script' : 'yes_final', to: v.kind === 'script' ? 'script' : 'shots', at: v.made_at + 7200, version: v.number, words: '', comments: f.comments.filter(c => c.version_id === v.id).map(({ t, text, status, change_made }) => ({ t, text, status, change_made })) }))
  const said = (kind: 'script' | 'final', id: string): Stage['decisions'] => {
    const i = table.findIndex(r => r[0] === id)
    const back = loops.filter(l => l.from === id).map(l => ({ decision: 'rework' as Decision, at: l.at, words: '', by: 'owner' as const, version: l.version }))
    const v = f.versions.find(x => x.kind === kind)
    return i < h && v ? [...back, { decision: 'approve', at: v.made_at + 9000, words: '', by: 'owner', version: v.number }] : back
  }
  const made: Record<string, Made> = {
    idea: { plan: { date: String(item.due ?? ''), show: item.show_name, topic: item.title, languages: 'Telugu+English', platforms: 'Instagram+YouTube', notes: '' } },
    research: { facts, careful: 'Do not say how many ships there were. The numbers differ.' },
    story: { ideas, why: 'It opens with a question that everybody can feel, and the answer is a real wall that people can visit.' },
    script: { changed: ['Line 2 said “a thousand ships”. No source says that, so the number is gone.'], versions: f.versions.filter(v => v.kind === 'script').map(({ id, number, made_at, change_plan }) => ({ id, number, made_at, change_plan })) },
    places: { files: [{ path: shipJpg, kind: 'image', label: 'picture', name: 'The trading ship', note: 'Dark wood, one square sail' }] },
    shots: { files: [1, 2, 3].map(shot => ({ path: shipJpg, kind: 'image' as const, label: 'still', shot, t0: (shot - 1) * 8, t1: shot * 8 })) },
    checks: { checks: f.final?.checks ?? NONE },
    found: { reports: [{ outlet: 'Sample weather office', official: true, title: 'Rain warning for coastal districts', link: 'https://example.com/a', at: T - 9000, story: 'Rain' }, { outlet: 'Sample paper one', official: false, title: 'Heavy rain likely tonight', link: 'https://example.com/b', at: T - 7000, story: 'Rain' }] },
    checked: { claims: [{ number: 1, claim: 'Rain is expected on the coast tonight.', links: [{ outlet: 'Sample weather office', link: 'https://example.com/a' }, { outlet: 'Sample paper one', link: 'https://example.com/b' }] }] },
    written: { words: { headline: 'ఈ రాత్రి తీరంలో వర్షం', headline_en: 'Rain on the coast tonight', facts: ['ఈ రాత్రి తీర ప్రాంతాల్లో వర్షం పడే అవకాశం ఉంది.'], caption: '' } },
    designed: { checks: f.final?.checks ?? NONE },
  }
  if (news) made.ready = {}
  let next = false
  const stages: Stage[] = table.map(([id, name, who, what], i) => {
    let s: StageState = i < h ? 'done' : i === h ? state : 'later'
    if (i > h && !next && !['next', 'blocked', 'ended'].includes(state)) { s = 'next'; next = true }
    if (i > h && ['ended'].includes(state)) s = 'skipped'
    const own = f.steps.filter(x => DOING[x.name]?.[0] === id)
    const has = i < h
    const decisions = news ? (id === 'ready' && st === 'in_reserve' ? [{ decision: 'approve' as Decision, at: T, words: '', by: 'checks' as const, version: 1 }] : []) : id === 'yes_script' ? said('script', id) : id === 'yes_final' ? said('final', id) : []
    return { id, name, state: s, who: [...new Set(own.map(o => o.agent))].length ? [...new Set(own.map(o => o.agent))] : [who], what, started: own[0]?.started ?? null, ended: has ? own.at(-1)?.ended ?? T - (h - i) * 5400 : null, from_other: item.language === 'en' && i < 5,
      steps: own.map(({ kind: _, ...o }) => ({ ...o, known: true })), decisions, back: loops.filter(l => l.to === id), made: has || (id === 'script' && f.script && i < h) ? made[id] ?? {} : {} }
  })
  return { kind: item.kind, here, sentence, stages, loops, ...(st === 'released' ? { posted_at: T } : {}) }
}
