import { useState } from 'react'
import { fileUrl, markPosted } from '../../api'
import { mmss, when } from '../../format'
import { refreshAll, say, usePoll } from '../../hooks'
import { Icon } from '../../icons'
import { Loading, Page, Panel, Problem, Tick } from '../../parts'
import { Copy, Now, useAct } from '../kit'
import './style.css'

interface Text { id: string; name: string; text: string; length: number; limit: number; counted_in: string; yours: boolean }
interface Pack { film: { id: number; title: string; show: string; status: string; due: string }; state: string; sentence: string; next: string; hook: number; hooks: { number: number; te_script: string; en: string; best: boolean; made: boolean }[]; copy: Text[]; cover_text: string
  files: { covers: Record<string, string | null>; note: string }; films: { '9:16': string | null; '16:9': string | null; note: string }; clips: { file: string; hook: string; why: string; seconds: number }[]; clips_note: string
  settings: Record<'ai_label' | 'paid', { on: boolean; must: boolean; why: string }>; credits: (string | { credit?: string; source?: string })[]; credits_note: string; folder: string; outdated: boolean }
interface Row { film: Pack['film']; state: string; sentence: string; next: string; title: string; cover: string | null }

export function PostPack({ id }: { id?: string }) { return id ? <One id={id} /> : <All /> }

function All() {
  const { data, error } = usePoll<{ packs: Row[] }>('/packs', 10_000)
  return <Page title="Post packs" lead="Every finished film with all it needs to be posted."><Loading error={error} has={!!data} />
    {data && <Panel title="Finished films" note={data.packs.length}>{data.packs.length ? <ul className="plain simple-list">{data.packs.map(p => <li key={p.film.id}><div><h3><a href={`#/pack/${p.film.id}`}>{p.film.title}</a></h3><p className="muted">{p.sentence} {p.next}</p></div><a className="btn" href={`#/pack/${p.film.id}`}>Open</a></li>)}</ul> : <p className="quiet">No film is finished yet. A pack is made after you approve a film.</p>}</Panel>}</Page>
}

function One({ id }: { id: string }) {
  const { data: p, error } = usePoll<Pack>(`/pack/${id}`, 6000)
  const act = useAct()
  const open = p?.film.status === 'in_reserve' || p?.film.status === 'approved'
  async function posted() { try { await markPosted(Number(id)); say('Marked as posted. It comes back in 10 days.'); refreshAll() } catch (e) { act.setError((e as Error).message) } }
  if (!p) return <Page title="Post pack"><Loading error={error} has={false} /></Page>
  const none = p.state !== 'ready'
  return (
    <><a className="page-back" href="#/pack"><Icon.back />Post packs</a>
      <Page title={p.film.title} lead={p.film.due ? `Planned for ${when(p.film.due)}` : undefined}>
        <Now sentence={p.sentence} then={p.next}>{open && !none && <button className="btn btn-teal" disabled={act.busy} onClick={() => void posted()}>I posted it</button>}{p.state === 'failed' && <button className="btn" onClick={() => void act.run(`/pack/${id}/again`)}>Write it again</button>}</Now>
        <Problem>{act.error}</Problem>
        {p.outdated && <p className="note-box is-watch">A newer version of this film was approved. <button className="btn btn-small" onClick={() => void act.run(`/pack/${id}/again`)}>Make the pack again</button></p>}
        {!none && <div className="two">
          <div className="stack-20">
            <Panel title="Texts to copy">{p.copy.map(t => <Words key={`${p.hook}${t.id}${t.text}`} t={t} id={id} hook={p.hook} />)}</Panel>
            <Panel title="Opening" note="The hook that starts the film and its texts"><div className="pad options">{p.hooks.map(h => <button key={h.number} type="button" className="option" aria-pressed={h.number === p.hook} disabled={act.busy} onClick={() => void act.run(`/pack/${id}/hook`, { hook: h.number })}><span lang="te">{h.te_script}</span><span className="muted">{h.en}</span>{h.best && <span className="good-text">The writer's choice</span>}</button>)}</div></Panel>
          </div>
          <aside className="stack-20">
            <Panel title="Files"><div className="pad"><div className="pack-covers">{Object.entries(p.files.covers).map(([k, v]) => v && <figure key={k}><img src={fileUrl(v)} alt={`Cover ${k}`} /><figcaption className="muted">Cover {k}</figcaption></figure>)}</div>
              {(['9:16', '16:9'] as const).map(k => p.films[k] && <p key={k}><a href={fileUrl(p.films[k]!)} download>Film {k}, {k === '9:16' ? 'for phones' : 'for YouTube'}</a></p>)}{p.films.note && <p className="muted">{p.films.note}</p>}
              <div><p className="muted">Everything is in this folder on your Mac:</p><p className="path">{p.folder}</p><Copy text={p.folder} name="folder" /></div></div></Panel>
            <Panel title="Clips" note={p.clips.length || undefined}>{p.clips.length ? <ul className="plain simple-list">{p.clips.map(c => <li key={c.file}><div><a href={fileUrl(c.file)} download>{c.hook}</a><p className="muted">{mmss(c.seconds)}. {c.why}</p></div></li>)}</ul> : <p className="quiet">{p.clips_note}</p>}</Panel>
            <Panel title="Labels"><div className="pad">{([['ai_label', 'Made with AI label'], ['paid', 'Paid promotion']] as const).map(([k, name]) => <div key={k}><Tick label={name} on={p.settings[k].on} onChange={v => { if (!p.settings[k].must) void act.run(`/pack/${id}`, { hook: p.hook, settings: { [k]: v } }) }} /><p className="muted">{p.settings[k].why}</p></div>)}</div></Panel>
            <Panel title="Picture credits">{p.credits.length ? <ul className="plain simple-list">{p.credits.map((c, n) => <li key={n}>{typeof c === 'string' ? c : c.credit}</li>)}</ul> : <p className="quiet">{p.credits_note}</p>}</Panel>
          </aside></div>}
      </Page></>
  )
}

function Words({ t, id, hook }: { t: Text; id: string; hook: number }) {
  const [edit, setEdit] = useState<string | null>(null)
  const act = useAct()
  return (
    <div className="pack-text"><header><h3>{t.name}</h3><span className="muted">{t.yours ? 'Yours. ' : ''}{t.length} of {t.limit} {t.counted_in}</span></header>
      {edit === null ? <p lang="te">{t.text}</p> : <textarea lang="te" aria-label={t.name} rows={Math.min(10, edit.split('\n').length + 2)} value={edit} onChange={e => setEdit(e.target.value)} />}
      <Problem>{act.error}</Problem>
      <div className="btns">{edit === null ? <><Copy text={t.text} name={t.name} /><button className="btn btn-small btn-quiet" onClick={() => setEdit(t.text)}>Edit</button></>
        : <><button className="btn btn-small btn-teal" disabled={act.busy} onClick={() => void act.run(`/pack/${id}`, { hook, texts: { [t.id]: t.id === 'hashtags' ? edit.split(/\s+/).filter(Boolean) : edit } }, 'Saved. Your text is used.').then(r => r && setEdit(null))}>Save</button><button className="btn btn-small btn-quiet" onClick={() => setEdit(null)}>Close</button></>}</div></div>
  )
}
