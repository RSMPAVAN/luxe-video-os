import { useState, type ReactNode } from 'react'
import { fileUrl } from './api'
import { Icon } from './icons'
import { isPicture, isWaiting, statusText } from './format'
import type { Item, Status } from './types'

export const Sample = ({ on }: { on: boolean }) => (on ? <span className="sample">Sample</span> : null)

export const StatusText = ({ status, text }: { status: Status; text?: string }) => (
  <span className={`status ${isWaiting(status) ? 'is-waiting' : status === 'blocked' ? 'is-problem' : ['released', 'in_reserve', 'approved'].includes(status) ? 'is-good' : ''}`}>{text ?? statusText(status)}</span>
)

/** The cover, or for a script the first letter of its language, because there is no picture yet. */
export function Preview({ item, className = '' }: { item: Item; className?: string }) {
  const [broken, setBroken] = useState('')
  const cover = item.cover && isPicture(item.cover) && item.cover !== broken ? item.cover : null
  const script = item.status === 'script_wait' || item.status === 'writing'
  return (
    <span className={`preview preview-${item.kind} ${className}`}>
      {cover && !script ? <img src={fileUrl(cover)} alt="" onError={() => setBroken(cover)} />
        : !script && item.video ? <video src={fileUrl(item.video) + '#t=1'} muted playsInline preload="metadata" tabIndex={-1} />
        : <span className="preview-letter" aria-hidden="true">{item.language === 'te' ? <span lang="te">అ</span> : 'A'}</span>}
    </span>
  )
}

export const Problem = ({ children }: { children: ReactNode }) => (children ? <p className="problem" role="alert">{children}</p> : null)

export function Page({ title, lead, children, side }: { title: ReactNode; lead?: ReactNode; children: ReactNode; side?: ReactNode }) {
  return (
    <>
      <header className="page-head">
        <div><h1>{title}</h1>{lead && <p className="lead">{lead}</p>}</div>
        {side}
      </header>
      {children}
    </>
  )
}

/** First load, or the connection is lost. Old data stays on the screen under the message. */
export function Loading({ error, has }: { error: string; has: boolean }) {
  if (error) return <Problem>{has ? `${error.replace(/[.\s]*$/, '.')} You are looking at the last known state.` : error}</Problem>
  return has ? null : <p className="muted loading">Loading</p>
}

export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="empty"><h2>{title}</h2>{children && <p>{children}</p>}</div>
)

export function Fold({ title, note, children, open }: { title: string; note?: ReactNode; children: ReactNode; open?: boolean }) {
  return (
    <details className="fold" open={open}>
      <summary><span className="fold-title">{title}</span>{note !== undefined && <span className="fold-note">{note}</span>}<span className="fold-mark"><Icon.back /></span></summary>
      <div className="fold-body">{children}</div>
    </details>
  )
}

export function Choice<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div className="choice" role="group" aria-label={label}>
      {options.map(([v, text]) => <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>{text}</button>)}
    </div>
  )
}
export const Tick = ({ label, on, onChange }: { label: string; on: boolean; onChange: (v: boolean) => void }) => (
  <label className="tick"><input type="checkbox" checked={on} onChange={e => onChange(e.target.checked)} /><span>{label}</span></label>
)
