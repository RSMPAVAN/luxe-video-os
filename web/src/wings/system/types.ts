export interface System {
  state: 'good' | 'watch' | 'problem'; sentence: string; since: number; version: string
  alerts: { id: number; level: 'problem' | 'watch'; what: string; do: string; since: number }[]
  jobs: { name: string; ok: boolean | null; last: number | null; next: number | null; note: string }[]
  queue: { agent: number; work: number; waiting: number; failed: number }
  cost: {
    today: number; month: number; day_cap: number; month_cap: number; film_cap: number
    days: { day: string; usd: number; tokens: number }[]; by_show: { show: string; usd: number; tokens: number; films: number }[]
    services: { name: string; used: number | null; limit: number | null; unit: string; note: string }[]
    dear: { film_id: number; title: string; usd: number; tokens: number; seconds: number | null }[]
  }
  gpu: { mac: { name: string; busy: number | null; memory_gb: number | null; of_gb: number | null; mac_memory_free: number | null }
    colab: { state: 'working' | 'lost' | 'check' | 'off' | 'never'; sentence: string; machine: string | null; job: string | null; since: number | null; made: number | null; total: number | null; units_now: number | null; units_most: number | null; limit_film: number | null
      runs: { at: number; job: string; machine: string | null; units: number; ended: string; given_back: boolean }[] } }
  quality: {
    ran: number | null; running?: boolean; passed: number; total: number; groups: { name: string; passed: number; total: number; note: string }[]
    history: { at: number; passed: number; total: number }[]
    owner: { approved_first_time: number; decided: number; sent_back: number; reasons: { text: string; n: number }[] }
  }
  speed: { name: string; n: number; p50: number | null; p95: number | null; errors: number }[]
  faults: { id: number; where: string; what: string; n: number; first: number; last: number; film_id: number | null }[]
  health: { name: string; ok: boolean | null; value: string; help: string }[]
  backup: { last: number | null; copies: number; restore_tested: number | null }
}
