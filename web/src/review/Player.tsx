import { useImperativeHandle, useRef, useState, type Ref } from 'react'
import { fileUrl } from '../api'
import { isPicture, mmss } from '../format'
import { Icon } from '../icons'
import { Choice } from '../parts'
import { useStored } from '../store'
import type { Item, NewComment, Version } from '../types'

export interface PlayerHandle { pause(): number; seek(t: number): void }
type Cover = 'instagram' | 'youtube' | 'none'

export function Player({ ref, item, version, marks, title }: { ref?: Ref<PlayerHandle>; item: Item; version: Version; marks: NewComment[]; title: string }) {
  const video = useRef<HTMLVideoElement>(null)
  const [t, setT] = useState(0)
  const [length, setLength] = useState(item.seconds ?? 0)
  const [playing, setPlaying] = useState(false)
  const [broken, setBroken] = useState(false)
  const [cover, setCover] = useStored<Cover>('phone-buttons', 'instagram')
  useImperativeHandle(ref, () => ({
    pause() { video.current?.pause(); return video.current?.currentTime ?? 0 },
    seek(x) { if (video.current) { video.current.pause(); video.current.currentTime = x } setT(x) },
  }), [])
  const src = fileUrl(version.path)

  if (isPicture(version.path)) {
    return <figure className="player player-post"><img src={src} alt={`The finished picture for: ${title}`} /></figure>
  }
  const toggle = () => { const v = video.current; if (v) void (v.paused ? v.play().catch(() => setBroken(true)) : v.pause()) }
  const seek = (x: number) => { if (video.current) video.current.currentTime = x; setT(x) }
  const tall = item.kind !== 'bulletin'

  return (
    <section className={`player ${tall ? 'player-phone' : 'player-wide'}`} aria-label="Film">
      <div className="screen">
        <video ref={video} src={src} playsInline preload="metadata" onClick={toggle}
          onTimeUpdate={e => setT(e.currentTarget.currentTime)} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
          onLoadedMetadata={e => { if (isFinite(e.currentTarget.duration)) setLength(e.currentTarget.duration) }} onError={() => setBroken(true)} />
        {tall && cover !== 'none' && <PhoneButtons app={cover} title={title} />}
        {broken && <p className="screen-message">This film file could not be played.</p>}
      </div>
      <div className="controls">
        <button className="btn btn-icon" onClick={toggle} aria-label={playing ? 'Pause' : 'Play'}>{playing ? <Icon.pause /> : <Icon.play />}</button>
        <div className="scrub">
          <input type="range" min={0} max={length || 1} step={0.1} value={Math.min(t, length || 1)} onChange={e => seek(+e.target.value)} aria-label="Place in the film" aria-valuetext={mmss(t)} style={{ '--at': `${length ? (t / length) * 100 : 0}%` } as React.CSSProperties} />
          {length > 0 && marks.map((m, i) => m.t !== null && <i key={i} className="mark" style={{ left: `calc(11px + (100% - 22px) * ${m.t / length})` }} />)}
        </div>
        <span className="time">{mmss(t)} of {mmss(length)}</span>
      </div>
      {tall && <Choice label="Buttons drawn over the film" value={cover} onChange={setCover} options={[['instagram', 'Instagram'], ['youtube', 'YouTube'], ['none', 'No buttons']]} />}
    </section>
  )
}

/** Where the real apps put their buttons, so hidden subtitles are noticed. */
function PhoneButtons({ app, title }: { app: 'instagram' | 'youtube'; title: string }) {
  const G = ({ d, label }: { d: string; label: string }) => <span><svg viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"><path d={d} /></svg>{label}</span>
  const heart = 'M12 20S4 15 4 9a4 4 0 0 1 8-1.5A4 4 0 0 1 20 9c0 6-8 11-8 11Z', talk = 'M4 12a8 8 0 1 1 3.5 6.6L4 20l1.200-3.800A8 8 0 0 1 4 12Z'
  const send = 'M21 3 3 10l7 3 3 7 8-17ZM10 13 21 3', up = 'M7 11v9H4v-9zM7 11l4-8c2 0 3 1 2.5 3L13 9h6l-1.5 11H7', down = 'M17 13V4h3v9zM17 13l-4 8c-2 0-3-1-2.5-3l.5-3H5L6.5 4H17'
  return (
    <div className={`phone-buttons ${app}`} aria-hidden="true">
      <div className="rail">
        {app === 'instagram' ? <><G d={heart} label="Like" /><G d={talk} label="Reply" /><G d={send} label="Send" /><G d="M6 4h12v16l-6-5-6 5z" label="Save" /></>
          : <><G d={up} label="Like" /><G d={down} label="Dislike" /><G d={talk} label="Reply" /><G d="M13 5l8 7-8 7v-4c-5 0-8 1-10 4 0-6 4-10 10-10z" label="Share" /></>}
        <span><i className="disc" /></span>
      </div>
      <div className="caption"><b><i className="disc" />LUXE Studios <em>{app === 'instagram' ? 'Follow' : 'Subscribe'}</em></b><p>{title}</p></div>
    </div>
  )
}
