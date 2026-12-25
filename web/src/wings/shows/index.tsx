import { useState } from 'react'
import { shortDay, when } from '../../format'
import { usePoll } from '../../hooks'
import { Loading, Page, Panel, Tabs } from '../../parts'
import { Now, Path, Sure, useAct, type PathStep } from '../kit'
import './style.css'

interface Episode { episode: number; date: string; title: string; type: string; area: string; lead: string; problem: string; twist: string; format?: string; part?: number; parts?: number; topic?: string; festival: string; state: string; sentence: string; needed: string; link: string; steps: PathStep[] }
interface Room { show: string; name: string; what: string; next: Episode | null; then: string; needed: { episode: number; title: string; what: string; link: string }[]
  progress: { by: string; target: number | null; made: number; in_work: number; planned: number; groups: { name: string; target: number | null; made: number; in_work: number; planned: number }[] }
  stories: Episode[]; stories_total: number; festivals: { date: string; name: string; sentence: string }[]; formats?: { id: string; name: string; shape: string }[]
  plan?: { running: boolean; sentence: string; can_undo: boolean } }

const TABS: [string, string][] = [['shows/animals', 'Animal stories'], ['shows/potta_man', 'Potta Man'], ['shows/explainers', 'Explainers']]

export function ShowsRoom({ id = 'animals' }: { id?: string }) {
  const [q, setQ] = useState('')
  const { data: r, error } = usePoll<Room>(`/rooms/${id}?q=${encodeURIComponent(q)}`, 10_000)
  const plan = usePoll<{ plan: NonNullable<Room['plan']> }>('/rooms', 30_000).data?.plan
  const act = useAct()
  const need = r?.needed[0]
  return (
    <Page title="Daily shows" lead={r?.what}>
      <Tabs label="Shows" here={`shows/${id}`} tabs={TABS} />
      <Loading error={error} has={!!r} />
      {r && <>
        {need ? <Now sentence={r.then} need={`${need.title}. ${need.what}`}><a className="btn btn-gold" href={need.link}>Open</a></Now> : plan && !plan.running && <Now sentence={plan.sentence} />}
        <div className="two">
          <Panel title="Stories" note={`${r.stories_total} saved. A used story never comes back.`}>
            <div className="shows-search"><input type="search" aria-label="Search the stories" placeholder="Search a story, a place or a twist" value={q} onChange={e => setQ(e.target.value)} /></div>
            {r.stories.length ? <div className="shows-scroll" role="region" aria-label="Table of stories" tabIndex={0}><table className="table"><thead><tr><th>No.</th><th>Story</th><th>Kind</th><th>Day</th><th>State</th></tr></thead><tbody>{r.stories.map(s => (
              <tr key={s.episode}><td>{s.episode}</td><th scope="row">{s.link ? <a href={s.link}>{s.title}</a> : s.title}{s.part ? <p className="muted">Part {s.part} of {s.parts}</p> : null}{s.twist && <p className="muted">{s.twist}</p>}</th><td className="muted">{s.type || s.area}{s.format ? `, ${s.format.toLowerCase()}` : ''}</td><td className="muted">{shortDay(s.date)}</td><td className={s.needed ? 'gold-text' : 'muted'}>{s.sentence}</td></tr>))}</tbody></table></div>
              : <p className="quiet">{q ? 'No story has these words.' : 'No story yet.'}</p>}
          </Panel>
          <aside className="stack-20">
            <Panel title="Next episode">{r.next ? <><div className="pad"><div><h3>{r.next.link ? <a href={r.next.link}>{r.next.title}</a> : r.next.title}</h3><p className="muted">{[when(r.next.date), r.next.type || r.next.area, r.next.festival].filter(Boolean).join(', ')}</p></div></div><Path steps={r.next.steps} /></> : <p className="quiet">{plan?.sentence ?? 'Nothing is planned.'}</p>}</Panel>
            <Panel title="How far we are" note={r.progress.target ? `${r.progress.made} of ${r.progress.target}` : `${r.progress.made} made`}><ul className="plain shows-groups">{r.progress.groups.map(g => (
              <li key={g.name}><span>{g.name}</span><span className="muted">{g.target ? `${g.made} of ${g.target}` : g.made}</span>{g.target ? <span className="meter-bar" aria-hidden="true"><i style={{ width: `${(g.made / g.target) * 100}%` }} /></span> : null}</li>))}</ul></Panel>
            {r.festivals.length > 0 && <Panel title="Festivals ahead"><ul className="plain simple-list">{r.festivals.map(f => <li key={f.date + f.name}><span>{f.name}</span><span className="muted">{shortDay(f.date)}</span></li>)}</ul></Panel>}
            {plan?.can_undo && <Sure label="Bring the old plan back" question="Bring back the plan from before 25 December? New films that already began stay." yes="Yes, bring it back" busy={act.busy} onYes={() => void act.run('/plan/undo', {}, 'The old plan is back.')} />}
          </aside>
        </div></>}
    </Page>
  )
}
