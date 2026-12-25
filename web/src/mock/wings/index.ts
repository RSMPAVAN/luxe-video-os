import { answer as approvals } from './approvals'
import { answer as shows } from './shows'
import { answer as movies } from './movies'
import { answer as encounter } from './encounter'
import { answer as brand } from './brand'
import { answer as characters } from './characters'
import { answer as postpack } from './postpack'
import { answer as releases } from './releases'
import { answer as requests } from './requests'
import { answer as system } from './system'
import { answer as ideas } from './ideas'

const ALL = [system, ideas, approvals, shows, movies, encounter, brand, characters, postpack, releases, requests]
export function wings(method: string, path: string, body?: unknown): unknown {
  for (const a of ALL) { const r = a(method, path, body); if (r !== undefined) return r }
  return undefined
}
