import { useState } from 'react'
import { fileUrl } from '../../api'
import { usePoll } from '../../hooks'
import { Loading, Page, Panel, Problem, Tabs, Tick } from '../../parts'
import { Copy, Upload, useAct } from '../kit'
import './style.css'

export interface Character { id: string; name: string; nature: string; wants: string; look: string; voice: string; shows: string; picture: string | null; state: string; state_text: string; usable: boolean; need: string; next: string; open_point: string; sheets: { id: number; path: string; state: string; problem: string }[] }
interface List { ours: Character[]; brands: { brand_id: number; brand: string; characters: Character[] }[]; rule: string }
export const LIBRARY: [string, string][] = [['characters', 'Characters'], ['library', 'Brand and sounds']]

export function Characters() {
  const { data, error } = usePoll<List>('/characters', 10_000)
  const [pick, setPick] = useState('')
  const all = data ? [...data.ours, ...data.brands.flatMap(b => b.characters)] : []
  const one = all.find(c => c.id === pick) ?? all[0]
  const tiles = (cs: Character[]) => <ul className="plain characters-tiles">{cs.map(c => <li key={c.id}><button aria-pressed={one?.id === c.id} onClick={() => setPick(c.id)}>
    {c.picture ? <img src={fileUrl(c.picture)} alt="" loading="lazy" /> : <span className="characters-none">No sheet yet</span>}<strong>{c.name}</strong><span className={c.usable ? 'good-text' : c.need ? 'gold-text' : 'muted'}>{c.usable ? 'Ready to use' : c.need || c.state_text}</span></button></li>)}</ul>
  return (
    <Page title="Characters" lead="Every film uses these sheets, so a character always looks the same. A sheet is used only after your yes.">
      <Tabs label="Library" here="characters" tabs={LIBRARY} /><Loading error={error} has={!!data} />
      {data && one && <div className="two">
        <div className="stack-20"><Panel title="Ours"><div className="pad">{tiles(data.ours)}</div></Panel>
          <Panel title="Characters of brands" note={data.rule}>{data.brands.some(b => b.characters.length) ? data.brands.filter(b => b.characters.length).map(b => <div key={b.brand_id} className="pad"><h3>{b.brand}</h3>{tiles(b.characters)}</div>) : <p className="quiet">None yet. A brand's character is made in the brand studio.</p>}</Panel></div>
        <aside><Sheet key={one.id} c={one} /></aside></div>}
    </Page>
  )
}

function Sheet({ c }: { c: Character }) {
  const act = useAct()
  const [words, setWords] = useState('')
  const [hoodie, setHoodie] = useState(false)
  const order = usePoll<{ sheet_order?: string }>(`/characters/${c.id}`, 60_000).data?.sheet_order
  const newest = c.sheets[0]
  const decide = (decision: string) => void act.run(`/characters/${c.id}/decision`, { sheet_id: newest!.id, decision, words }, decision === 'approve' ? `${c.name} can be used now.` : 'A new sheet is needed.')
  return (
    <Panel title={c.name}><div className="pad">
      {newest && <a href={fileUrl(newest.path)} target="_blank" rel="noreferrer"><img className="characters-sheet" src={fileUrl(newest.path)} alt={`Character sheet of ${c.name}`} /></a>}
      <p className={c.usable ? 'good-text' : ''}>{c.state_text}</p>
      {c.open_point && <p className="note-box is-watch">{c.open_point}</p>}
      {newest && newest.state === 'waiting' && !c.open_point && <><textarea rows={2} aria-label="What should change" placeholder="What should change? Only needed for a no." value={words} onChange={e => setWords(e.target.value)} />
        <div className="btns"><button className="btn btn-gold" disabled={act.busy} onClick={() => decide('approve')}>Approve</button><button className="btn" disabled={act.busy} onClick={() => decide('reject')}>Not this one</button></div></>}
      {c.id === 'potta_man' && c.open_point && <Tick label="The back says COMING SOON BY RTC BUS" on={hoodie} onChange={setHoodie} />}
      <Upload path={`/characters/${c.id}/sheet`} label="Add a new sheet" accept=".png,.jpg,.jpeg" extra={hoodie ? { hoodie_changed: 'true' } : undefined} done="The sheet is added. Look at it and decide." />
      <Problem>{act.error}</Problem>
      <dl className="characters-facts"><dt>Nature</dt><dd>{c.nature}</dd>{c.wants && <><dt>Always wants</dt><dd>{c.wants}</dd></>}{c.look && <><dt>Look</dt><dd>{c.look}</dd></>}{c.shows && <><dt>Show</dt><dd>{c.shows}</dd></>}</dl>
      {order && <div><p className="muted">Text for your picture tool, to make a sheet:</p><Copy text={order} name="sheet text" /></div>}
    </div></Panel>
  )
}
