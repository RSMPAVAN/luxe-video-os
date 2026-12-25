// Invented numbers, only to see the page.
import type { System } from '../../wings/system/types'
const now = Date.now() / 1000, H = 3600
const day = (n: number) => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10)
const system = (days: number): System => ({
  state: 'watch', sentence: 'Working. One thing to watch.', since: now - 9 * H, version: 'sample',
  alerts: [{ id: 1, level: 'watch', what: 'Only 22 GB of disk space is left', do: 'Move old finished films to another disk.', since: now - 5 * H }],
  jobs: [['News collection', true, .4, ''], ['Hourly news post', true, .7, ''], ['9 am screenplays', true, 8, 'Two scripts were written'], ['Release calendar', true, .1, ''], ['Backup', true, 14, ''], ['Approval email', null, 0, 'Not connected yet']].map(([name, ok, h, note]) => ({ name: name as string, ok: ok as boolean | null, last: h ? now - (h as number) * H : null, next: null, note: note as string })),
  queue: { agent: 2, work: 1, waiting: 3, failed: 1 },
  cost: { today: 0, month: 1.2, day_cap: 5, month_cap: 60, film_cap: 5,
    days: Array.from({ length: days }, (_, i) => ({ day: day(days - 1 - i), usd: [0, .2, 0, .4, .1, .5, 0][i % 7]!, tokens: [310, 420, 280, 510, 460, 390, 220][i % 7]! * 1000 })),
    by_show: [{ show: 'Animal stories', usd: .4, tokens: 910000, films: 7 }, { show: 'Potta Man', usd: .3, tokens: 760000, films: 7 }, { show: 'Explainers', usd: .5, tokens: 540000, films: 3 }, { show: 'News Desk', usd: 0, tokens: 380000, films: 0 }],
    services: [{ name: 'Claude plan, 5 hours', used: 42, limit: 100, unit: 'percent', note: '' }, { name: 'Gemini voice, free plan', used: 38, limit: null, unit: 'requests today', note: 'Google does not tell the app what is left.' }, { name: 'Colab', used: null, limit: null, unit: '', note: 'On hold until the payment is fixed.' }],
    dear: [{ film_id: 3, title: 'The king who crossed the sea', usd: .5, tokens: 131000, seconds: 5400 }, { film_id: 6, title: 'The iron pillar that does not rust', usd: .2, tokens: 88000, seconds: 2900 }] },
  quality: { ran: now - 3 * H, passed: 57, total: 58, groups: [{ name: 'Telugu', passed: 11, total: 12, note: 'One word was joined to the next' }, { name: 'Facts with sources', passed: 10, total: 10, note: '' }, { name: 'News that must be refused', passed: 14, total: 14, note: '' }, { name: 'Hidden instructions in outside text', passed: 12, total: 12, note: '' }, { name: 'Permissions', passed: 10, total: 10, note: '' }],
    history: [5, 4, 3, 2, 1, 0].map((n, i) => ({ at: now - n * 24 * H, passed: 48 + i * 2 - (i === 5 ? 1 : 0), total: 58 })), owner: { approved_first_time: 9, decided: 14, sent_back: 4, reasons: [{ text: 'The start is slow', n: 3 }, { text: 'Telugu is bookish', n: 2 }] } },
  speed: [{ name: 'Writing a script', n: 14, p50: 210, p95: 420, errors: 0 }, { name: 'Voices of one film', n: 9, p50: 48, p95: 95, errors: 1 }, { name: 'Pages of the app', n: 5200, p50: .012, p95: .06, errors: 0 }],
  faults: [{ id: 1, where: 'Voices of one film', what: 'The voice service did not answer', n: 1, first: now - 20 * H, last: now - 20 * H, film_id: 6 }],
  health: [{ name: 'Claude Code', ok: true, value: 'installed', help: '' }, { name: 'Free disk space', ok: false, value: '22 GB', help: 'Less than 30 GB is left.' }], backup: { last: now - 14 * H, copies: 14, restore_tested: now - 40 * H },
})
export function answer(method: string, path: string): unknown {
  const m = /^\/system\?days=(\d+)$/.exec(path)
  if (method === 'GET' && m) return system(Number(m[1]))
  if (method === 'POST' && path === '/system/evals') return { ok: true }
  return undefined
}
