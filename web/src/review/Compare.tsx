import { useRef, useState } from 'react'
import { fileUrl } from '../api'
import { isPicture, when } from '../format'
import type { Item, Version } from '../types'

/** Two versions next to each other. Films start and stop together. */
export function Compare({ versions, item }: { versions: Version[]; item: Item }) {
  const newest = versions[0]!
  const [oldId, setOldId] = useState(versions[1]!.id)
  const old = versions.find(v => v.id === oldId) ?? versions[1]!
  const [playing, setPlaying] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const video = newest.kind === 'final' && !isPicture(newest.path)
  function together() {
    const all = [...(box.current?.querySelectorAll('video') ?? [])]
    if (playing) all.forEach(v => v.pause())
    else all.forEach((v, i) => { v.currentTime = all[0]!.ended ? 0 : all[0]!.currentTime; v.muted = i > 0; void v.play().catch(() => undefined) })
    setPlaying(!playing)
  }
  const oldLines = new Map(old.script?.lines.map(l => [String(l.id), l.te]))
  const side = (v: Version, label: string) => (
    <figure className={`side side-${item.kind}`}>
      <figcaption><strong>{label}</strong> <span className="muted">made {when(v.made_at)}</span></figcaption>
      {v.kind === 'script'
        ? <ol>{v.script?.lines.map(l => <li key={l.id} className={v === newest && oldLines.get(String(l.id)) !== l.te ? 'is-new' : ''}>{l.te}<span className="muted">{l.en}</span></li>)}</ol>
        : isPicture(v.path) ? <img src={fileUrl(v.path)} alt={label} /> : <video src={fileUrl(v.path)} playsInline preload="metadata" onEnded={() => setPlaying(false)} />}
    </figure>
  )
  return (
    <div>
      <div className="compare-top">
        {versions.length > 2 && <label className="inline">Compare with <select value={old.id} onChange={e => { setOldId(+e.target.value); setPlaying(false) }}>{versions.slice(1).map(v => <option key={v.id} value={v.id}>Version {v.number}</option>)}</select></label>}
        {video && <button className="btn" onClick={together}>{playing ? 'Pause both' : 'Play both together'}</button>}
        {video && <span className="muted">You hear version {old.number}.</span>}
      </div>
      <div className="compare" ref={box}>{side(old, `Version ${old.number}`)}{side(newest, `Version ${newest.number}, the newest`)}</div>
    </div>
  )
}
