import { useState } from 'react'
import { fileUrl } from '../api'
import { usePoll } from '../hooks'
import { Icon } from '../icons'
import { Choice, Empty, Loading, Page, Tabs } from '../parts'
import { LIBRARY } from '../wings/characters'
import type { Library } from '../types'

export function LibraryScreen() {
  const { data, error } = usePoll<Library>('/library', 30_000)
  const [pick, setPick] = useState('')
  const groups = data?.groups ?? []
  const group = groups.find(g => g.name === pick) ?? groups[0]
  return (
    <Page title="Characters" lead="Everything the crew can use again: brand, 3D models, voices and sounds.">
      <Tabs label="Library" here="library" tabs={LIBRARY} />
      <Loading error={error} has={!!data} />
      {group && <>
        <Choice label="Group" value={group.name} onChange={setPick} options={groups.map(g => [g.name, g.name])} />
        {group.items.length === 0 ? <Empty title="Nothing here yet">The crew adds things as films are made.</Empty> : (
          <ul className="plain library">
            {group.items.map(i => {
              const src = fileUrl(i.path)
              return (
                <li key={i.path} className={`asset asset-${i.kind}`}>
                  {i.kind === 'image' && <a href={src} target="_blank" rel="noreferrer" aria-label={`Open ${i.name}`}><img src={src} alt="" loading="lazy" /></a>}
                  {i.kind === 'video' && <video src={src + '#t=0.8'} controls playsInline preload="metadata" aria-label={i.name} />}
                  {i.kind === 'sound' && <div className="tile-sound"><Icon.sound /><audio src={src} controls preload="none" aria-label={i.name} /></div>}
                  {i.kind === 'model' && <div className="tile-model"><Icon.model /></div>}
                  <p>{i.name}</p>{i.note && <p className="muted">{i.note}</p>}
                </li>
              )
            })}
          </ul>
        )}
      </>}
    </Page>
  )
}
