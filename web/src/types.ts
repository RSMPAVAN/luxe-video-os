// The contract in docs/API.md, as types.
export type Kind = 'film' | 'post' | 'bulletin'
export type Status =
  | 'planned' | 'idea_wait' | 'writing' | 'script_wait' | 'producing' | 'final_wait'
  | 'approved' | 'in_reserve' | 'released' | 'rejected' | 'expired' | 'blocked'
export type When = number | string | null

/** Why a film stands still. See docs/api/trouble.md. */
export interface Trouble {
  class: 'wait' | 'fix' | 'owner'; stopped: boolean; step: string | null; reason: string; question: string
  can_try_again: boolean; next_try_at: number | null; waiting_since: number | null; told: boolean
}
export interface Item {
  id: number; kind: Kind; show: string; show_name: string; title: string; language: 'te' | 'en'
  status: Status; due: When; since: number; sample: boolean; careful: string; blocked_why: string
  step: string | null; steps_done: number; steps_total: number
  cover: string | null; video: string | null; seconds: number | null
  trouble?: Trouble | null
  journey?: ShortJourney                                     // only in /home
}
export interface Claude {
  paused: boolean; kind: 'five_hour' | 'seven_day' | null; resets_at: number | null; continues_at: number | null
  five: number | null; week: number | null; five_resets: number | null; week_resets: number | null
}
export interface Home {
  waiting: Item[]; working: Item[]; blocked: Item[]; ready: Item[]
  reserve: { ready: number; target: number; warning: boolean | string | null }
  claude: Claude; warnings: string[]; next_bulletin: { due: When; status: Status } | null
}
export interface Line { id: number | string; te: string; te_script: string; en: string; factual: boolean; sources: number[]
  speaker?: string; picture?: string; feeling?: string }
export interface Source { number: number; title: string | null; link: string | null; claim: string | null; confidence: string | null }
export interface Check { check: string; ok: boolean; value: string | number | null }
export interface Version {
  id: number; kind: 'script' | 'final'; number: number; path: string; change_plan: string; checks: Check[]; made_at: number
  script?: { lines: Line[]; sources?: Source[] }
  timeline?: { shot: number | string; t0: number; t1: number }[]
  score?: Record<string, unknown>
}
export interface Step {
  name: string; agent: string; kind: 'agent' | 'work'; status: 'queued' | 'running' | 'done' | 'failed'
  round: number; error: string; started: number | null; ended: number | null
}
export interface Comment { id: number; version_id: number; t: number | null; text: string; status: string; change_made: string }
export interface Film {
  item: Item; script: Version | null; final: Version | null; versions: Version[]; steps: Step[]; comments: Comment[]
  events: { at: number; what: string }[]; cost: number
  usage: { steps: number; tokens: number; five_hour: number | null; week: number | null }
}
export type Decision = 'approve' | 'rework' | 'reject'
export interface NewComment { t: number | null; text: string; changes_words: boolean }
export interface DecisionBody { version_id: number; decision: Decision; comments: NewComment[]; words: string }
export type LineEdit = Pick<Line, 'id' | 'te' | 'te_script' | 'en'>

export interface CalendarRow {
  id: number; date: string; show: string; show_name: string; topic: string; languages: string; platforms: string
  notes: string; sample: boolean; item: Item | null
}
export interface CheckedRow { date: string; show: string; topic: string; language: string; platforms: string; notes: string; problems: string[] }
export interface Shows {
  packs: { id: string; name: string; status: 'ready' | 'setup_needed' | 'planned' | 'coming_soon'; length: string }[]
  shows: { id: string; name: string; format: string; sample: boolean }[]
}
export interface Library { groups: { name: string; items: { name: string; path: string; kind: 'image' | 'video' | 'sound' | 'model'; note: string }[] }[] }
export interface Story {
  id: number | string; title: string; area: string; status: 'watching' | 'verified' | 'blocked' | 'waiting' | 'published'
  sources: { outlet: string; title: string; link: string; at: number | null; official: boolean }[]; updated: number
}
export interface News {
  clock: { next: number; script_by: number; final_by: number }; stories: Story[]; drafts: Item[]
  feeds: { outlet: string; address: string; group: string; works: boolean | null; checked: number | null; note: string }[]
}
export interface Agent {
  name: string; job: string; delivers: string; never: string; reviewed_by: string; model: string
  recent: { film_id: number; title: string; step: string; at: number }[]
}
export interface Crew { rooms: { name: string; agents: Agent[] }[] }
export interface Health { checks: { name: string; ok: boolean | null; value: string; help: string }[] }
export interface Settings {
  limits: Record<string, unknown>; prices: Record<string, unknown>; backups: { name: string; at: number; mb: number }[]
  sample: boolean; start_at_login: boolean; data_folder: string
}

// The journey: the same named stages for every film.
export type StageState = 'done' | 'now' | 'queued' | 'next' | 'waiting' | 'ready' | 'later' | 'skipped' | 'blocked' | 'ended'
export interface ShortJourney { here: string; sentence: string; stages: { id: string; name: string; state: StageState }[] }
export interface Loop { from: string; to: string | null; at: number; version: number | null; words: string; comments: { t: number | null; text: string; status: string; change_made: string }[] }
export interface MadeFile {
  path: string; kind: 'image' | 'video' | 'sound'; label: string; name?: string | number; note?: string; shot?: number | string; line?: number | string
  t0?: number; t1?: number; seconds?: number; text?: { te: string; te_script: string; en: string; speaker: string }
}
export interface Made {
  plan?: { date: string; show: string; topic: string; languages: string; platforms: string; notes: string }
  facts?: { number: number; claim: string; title: string; link: string; confidence: string }[]
  careful?: string
  ideas?: { hook: string; story: string; why_it_holds: string; risk: string; picked: boolean }[]
  why?: string; changed?: string[]
  versions?: { id: number; number: number; made_at: number; change_plan: string }[]
  files?: MadeFile[]; checks?: Check[]; score?: Record<string, unknown>
  other?: { name: string; files: MadeFile[]; text: string[] }[]
  reports?: { outlet: string; official: boolean; title: string; link: string; at: number | null; story: string }[]
  claims?: { number: number; claim: string; links: { outlet: string; link: string }[] }[]
  words?: { headline: string; headline_en: string; facts: string[]; caption: string }
  sent_back?: { by: string; at: number | null; problems: string[] }[]
}
export interface Stage {
  id: string; name: string; state: StageState; who: string[]; what: string; started: number | null; ended: number | null; from_other: boolean
  steps: (Omit<Step, 'kind'> & { known: boolean })[]
  decisions: { decision: Decision; at: number; words: string; by: 'owner' | 'checks'; version: number | null }[]
  back: Loop[]; made: Made
}
export interface Journey { kind: Kind; here: string; sentence: string; posted_at?: number; stages: Stage[]; loops: Loop[] }
