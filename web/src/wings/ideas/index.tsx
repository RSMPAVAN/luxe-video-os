import { useState } from 'react'
import { when } from '../../format'
import { go, usePoll } from '../../hooks'
import { Icon } from '../../icons'
import { Choice, Loading, Page, Panel, Problem } from '../../parts'
import { Field, Now, Path, Sure, Upload, useAct, useDraft, type PathStep } from '../kit'
import './style.css'

interface Named { id: string; name: string }
interface Card { id: number; title: string; show: string; show_name: string; state: string; sentence: string; needed: string; then: string; link: string; changed: number }
interface List { drafts: Card[]; made: Card[]; aside: Card[]; options: { shows: Named[]; follow: Named[]; movie_kinds: Named[]; files: { accept: string[]; mb: number } } }
interface Form { line: string; context: string; mood: string; length: string; date: string; follow: string; must_say: string[]; never_say: string[]; links: string[]; movie_title: string; movie_kind: string; movie_language: string; guest: string; brand: string }
interface Direction { title: string; show: string; hook: string; story: string; twist: string; why_it_fits: string; risk: string }
interface Idea extends Card {
  form: Form; steps: PathStep[]; files: { id: number; kind: string; name: string; text: string; note: string; state: string; sentence: string; url: string }[]
  directions: { state: string; sentence: string; options: Direction[]; pick: number | null; outdated: boolean }; repeats: string
  check: { ready: boolean; missing: { field: string; text: string }[]; blocks: string[]; warnings: { id: string; text: string }[]; day: { date: string; moves: { row_id: number; title: string; from: string; to: string }[] } | null } | null
  can: { change: boolean; set_aside: boolean; bring_back: boolean; copy: boolean; change_details: string }
}

export function Ideas({ id }: { id?: string }) { return id ? <One id={id} /> : <All /> }

function All() {
  const { data, error } = usePoll<List>('/ideas', 6000)
  const [text, setText] = useState('')
  const [show, setShow] = useState('help')
  const act = useAct()
  async function start() {
    const idea = await act.run<Idea>('/ideas', { text, show })
    if (idea) go(`ideas/${idea.id}`)
  }
  return (
    <Page title="My ideas" lead="Give a topic and what you know. The crew writes and makes the film. You approve the script and the film as always.">
      <Loading error={error} has={!!data} />
      <section className="ideas-new" aria-label="A new idea">
        <label htmlFor="idea" className="sr">Your idea</label>
        <textarea id="idea" rows={3} value={text} onChange={e => setText(e.target.value)} placeholder="Write your idea in Telugu, English or both. One line is enough." />
        <div className="ideas-shows"><p>Which show?</p><div className="ideas-pick" role="group" aria-label="Which show">{(data?.options.shows ?? []).map(s => <button key={s.id} type="button" aria-pressed={show === s.id} onClick={() => setShow(s.id)}>{s.name}</button>)}</div></div>
        <div><button className="btn btn-teal" disabled={act.busy || !text.trim()} onClick={() => void start()}>Add details</button><span className="muted ideas-hint">Nothing starts yet. You see everything before you press Create the video.</span></div>
        <Problem>{act.error}</Problem>
      </section>
      {data && <div className="stack-20">
        <Group title="Drafts" items={data.drafts} empty="No drafts. Your ideas are saved here while you write." />
        <Group title="In the studio" items={data.made} empty="None of your ideas is a film yet." />
        {data.aside.length > 0 && <Group title="Set aside" items={data.aside} empty="" />}
      </div>}
    </Page>
  )
}
const Group = ({ title, items, empty }: { title: string; items: Card[]; empty: string }) => (
  <Panel title={title} note={items.length || undefined}>{items.length ? <ul className="plain simple-list">{items.map(i => (
    <li key={i.id}><div><h3><a href={`#/ideas/${i.id}`}>{i.title}</a></h3><p className="muted">{i.show_name || 'Show not chosen'}. {i.needed || i.sentence}</p></div>{i.link ? <a className="btn btn-small" href={i.link}>Open</a> : <span className="muted">{when(i.changed)}</span>}</li>))}</ul> : <p className="quiet">{empty}</p>}</Panel>
)

function One({ id }: { id: string }) {
  const { data, error } = usePoll<Idea>(`/ideas/${id}`, 5000)
  const options = usePoll<List>('/ideas', 60_000).data?.options
  return <><a className="page-back" href="#/ideas"><Icon.back />My ideas</a>{data ? <Editor key={data.id} idea={data} options={options} error={error} /> : <Page title="My idea"><Loading error={error} has={false} /></Page>}</>
}

const lines = (s: string) => s.split('\n')
function Editor({ idea: i, options, error }: { idea: Idea; options?: List['options']; error: string }) {
  const { form: f, set, save, note, error: unsaved } = useDraft<Form & { show: string }>({ ...i.form, show: i.show }, `/ideas/${i.id}`)
  const act = useAct()
  const open = i.can.change
  const c = i.check
  async function create() {
    if (await save()) await act.run(`/ideas/${i.id}/create`, { seen: c?.warnings.map(w => w.id) ?? [] }, 'The crew starts with your idea.')
  }
  const text = (key: 'must_say' | 'never_say' | 'links', label: string, help: string) => <Field label={label} help={help}><textarea rows={2} value={f[key].join('\n')} disabled={!open} onChange={e => set(key, lines(e.target.value))} /></Field>
  return (
    <Page title={f.line || i.title || 'My idea'} side={<span className="save-note" role="status">{note}</span>}>
      <Loading error={error} has /><Problem>{unsaved}</Problem>
      {!open && <Now sentence={i.sentence} need={i.needed} then={i.then}>{i.link && <a className="btn btn-gold" href={i.link}>Open</a>}{i.can.change_details && <a className="btn" href={i.can.change_details}>Change details</a>}</Now>}
      {i.repeats && <p className="note-box is-watch">{i.repeats}</p>}
      <div className="two">
        <div className="stack-20">
          <Panel title="Your idea"><div className="form">
            <Field label="In one line" wide><input type="text" maxLength={200} value={f.line} disabled={!open} onChange={e => set('line', e.target.value)} /></Field>
            <Field label="What you know about it" wide help="Tell it as you would tell a friend. Telugu, English or both."><textarea rows={7} maxLength={10000} value={f.context} disabled={!open} onChange={e => set('context', e.target.value)} /></Field>
            <Field label="Show"><select value={f.show} disabled={!open} onChange={e => set('show', e.target.value)}>{options?.shows.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
            <div className="field"><span className="field-name">How closely should the crew follow you?</span><Choice label="How closely" value={f.follow} onChange={v => open && set('follow', v)} options={(options?.follow ?? []).map(x => [x.id, x.name])} /></div>
            {f.show === 'movie_reviews' && <><Field label="Movie"><input type="text" value={f.movie_title} disabled={!open} onChange={e => set('movie_title', e.target.value)} /></Field><Field label="Whose opinion"><select value={f.movie_kind} disabled={!open} onChange={e => set('movie_kind', e.target.value)}>{options?.movie_kinds.map(k => <option key={k.id} value={k.id}>{k.name}</option>)}</select></Field></>}
            {f.show === 'encounter' && <Field label="Guest" help="A living guest must agree first."><input type="text" value={f.guest} disabled={!open} onChange={e => set('guest', e.target.value)} /></Field>}
            {f.show === 'brand' && <Field label="Brand"><input type="text" value={f.brand} disabled={!open} onChange={e => set('brand', e.target.value)} /></Field>}
            <Field label="Wished day" help="Empty: the first good day."><input type="date" value={f.date} disabled={!open} onChange={e => set('date', e.target.value)} /></Field>
            <Field label="Mood"><input type="text" value={f.mood} disabled={!open} placeholder="Funny, calm, serious" onChange={e => set('mood', e.target.value)} /></Field>
            {text('must_say', 'Must be said', 'One in each line.')}{text('never_say', 'Must not be said', 'One in each line.')}
            <div className="is-wide">{text('links', 'Links', 'Public pages, one in each line.')}</div>
          </div></Panel>
          <Panel title="Photos, notes and voice" note={open && <Upload path={`/ideas/${i.id}/files`} label="Add a file" accept={options?.files.accept.join(',')} kind="btn btn-small" />}>
            {i.files.length ? <ul className="plain simple-list">{i.files.map(x => <File key={x.id} file={x} open={open} />)}</ul> : <p className="quiet">Add a photo, a PDF, a text or a voice note. The writer reads them as information. Photos are not shown in the film.</p>}</Panel>
        </div>
        <aside className="stack-20">
          {open && c && <Panel title="Create the video"><div className="pad">
            {c.missing.length > 0 && <ul className="plain">{c.missing.map(m => <li key={m.text} className="muted">{m.text}</li>)}</ul>}
            {c.blocks.map(b => <p key={b} className="note-box is-problem">{b}</p>)}
            {c.warnings.map(w => <p key={w.id} className="note-box is-watch">{w.text} You can still go on.</p>)}
            {c.day && <p>Your film is for {when(c.day.date)}.{c.day.moves.map(m => ` ${m.title} moves to ${when(m.to)}.`)}</p>}
            <button className="btn btn-teal" disabled={!c.ready || act.busy} onClick={() => void create()}>Create the video</button>
            <p className="muted">The script comes to you first. Nothing is filmed before your yes.</p><Problem>{act.error}</Problem></div></Panel>}
          <Panel title="Way of this idea"><Path steps={i.steps} /></Panel>
          <div className="btns">
            {i.can.copy && <button className="btn" onClick={() => void act.run<Idea>(`/ideas/${i.id}/copy`).then(n => n && go(`ideas/${n.id}`))}>Use it again</button>}
            {i.can.bring_back && <button className="btn" onClick={() => void act.run(`/ideas/${i.id}/bring_back`, {}, 'It is back in your drafts.')}>Bring it back</button>}
            {i.can.set_aside && <button className="btn btn-quiet" onClick={() => void act.run(`/ideas/${i.id}/set_aside`, {}, 'Set aside. Nothing is lost.')}>Set aside</button>}
          </div>
        </aside>
      </div>
      {open && <Versions idea={i} act={act} save={save} />}
    </Page>
  )
}

function File({ file: x, open }: { file: Idea['files'][number]; open: boolean }) {
  const act = useAct()
  const [note, setNote] = useState(x.note)
  return <li><div><strong>{x.name}</strong><p className="muted">{x.sentence}</p>{x.text && <p>{x.text}</p>}
    {open && <input type="text" aria-label={`Note for ${x.name}`} placeholder="What does it show?" value={note} onChange={e => setNote(e.target.value)} onBlur={() => note !== x.note && void act.run(`/ideas/files/${x.id}`, { note })} />}<Problem>{act.error}</Problem></div>
    {open && <Sure label="Take out" question="Take this file out of the idea? The file is kept." yes="Take it out" onYes={() => void act.run(`/ideas/files/${x.id}`, { take_out: true })} />}</li>
}

function Versions({ idea: i, act, save }: { idea: Idea; act: ReturnType<typeof useAct>; save: () => Promise<boolean> }) {
  const d = i.directions, busy = ['queued', 'working'].includes(d.state)
  return (
    <Panel title="Three ways to tell it" className="ideas-versions" note={<button className="btn btn-small" disabled={busy || act.busy} onClick={() => void save().then(ok => ok && act.run(`/ideas/${i.id}/versions`, {}))}>{d.options.length ? 'Show 3 others' : i.show === 'help' ? 'Help me choose' : 'Show me 3 versions'}</button>}>
      <div className="pad"><p className="muted">{d.state === 'none' ? 'You can skip this. If you want, the crew suggests three short versions first.' : d.outdated ? 'You changed the idea after these were made.' : d.sentence}</p>
        {d.options.length > 0 && <div className="options">{d.options.map((o, n) => <button key={n} type="button" className="option" aria-pressed={d.pick === n} onClick={() => void act.run(`/ideas/${i.id}/pick`, { pick: d.pick === n ? null : n })}><strong>{o.title}</strong><span>{o.hook}</span><span className="muted">{o.story}</span>{o.risk && <span className="muted">Careful: {o.risk}</span>}</button>)}</div>}</div>
    </Panel>
  )
}
