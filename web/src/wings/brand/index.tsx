import { useState } from 'react'
import { fileUrl, get } from '../../api'
import { when } from '../../format'
import { go, refreshAll, usePoll } from '../../hooks'
import { Icon } from '../../icons'
import { Choice, Empty, Loading, Page, Panel, Problem, Tick } from '../../parts'
import { Copy, Field, Now, Path, Sure, Upload, useAct, type PathStep } from '../kit'
import type { Character } from '../characters'
import './style.css'

interface Card { id: number; brand: string; product: string; style: string; deadline: string; picture: string | null; film_id: number | null; state: string; text: string; need: string; next: string; steps: PathStep[] }
interface Form { business_type: string; contact: string; email: string; product: string; main_points: string; context: string; audience: string; style: string; moods: string[]; must_say: string[]; never_say: string[]; length: number; language: string; deadline: string; place: string; props: string; music: string; elements: string; story_mode: string; story_text: string; rerelease: boolean; posted_by: string }
interface Idea { title: string; hook: string; story: string; ending: string; why_it_holds: string; risk: string }
interface Req extends Card {
  form: Form; characters: Character[]; files: { id: number; kind: string; kind_text: string; name: string; note: string; path: string | null; download: string; text_read: boolean; at: number }[]
  missing: { field: string; text: string }[]; advice: string[]; ideas: { state: string; pick: number | null; error: string; options: Idea[] }
  film: { id: number; title: string; link: string } | null; script: { number: number } | null; final: { number: number } | null
  rounds: { used: number; text: string }; answers: { id: number; what: string; answer: string; who: string; words: string; at: number }[]; paid_promotion: boolean
}
interface Options { business_types: string[]; styles: { id: string; name: string; example: string; cast: string[] }[]; moods: string[]; lengths: number[]; languages: { id: string; name: string }[]; language_note: string; story_modes: { id: string; name: string; note?: string }[]; file_kinds: { id: string; name: string }[]; only_here: string }
type Edit = Partial<Form> & { brand?: string; characters?: string[] }

const useOptions = () => usePoll<Options>('/brand/options', 300_000).data
const DOCS = '.png,.jpg,.jpeg,.pdf,.docx,.txt,.eml'

export function BrandRequest({ id }: { id?: string }) { return id ? <One id={id} build={false} /> : <All /> }
export function StoryBuilder({ id }: { id?: string }) { return id ? <One id={id} build /> : <All /> }

function All() {
  const { data: d, error } = usePoll<{ requests: Card[]; brands: { id: number; name: string }[]; only_here: string }>('/brand/requests', 10_000)
  const act = useAct()
  const [name, setName] = useState('')
  const [blank, setBlank] = useState('')
  const start = async () => { const r = await act.run<Req>('/brand/requests', { brand: name }); if (r) go(`story/${r.id}`) }
  return (
    <Page title="Brand studio" lead="Films for brands. You fill in what the brand wants, choose one of three ideas, and both of you say yes to the script and the film.">
      <Loading error={error} has={!!d} />
      <section className="ideas-new" aria-label="New brand film"><form className="movie-add is-plain" onSubmit={e => { e.preventDefault(); void start() }}>
        <Field label="Name of the brand"><input type="text" list="brand-names" value={name} onChange={e => setName(e.target.value)} /></Field><datalist id="brand-names">{d?.brands.map(b => <option key={b.id} value={b.name} />)}</datalist>
        <button className="btn btn-teal" disabled={act.busy || !name.trim()}>Start a brand film</button>
        <button type="button" className="btn" onClick={() => void get<{ text: string }>('/brand/blank-form').then(r => setBlank(r.text), e => act.setError((e as Error).message))}>Show the blank form for a brand</button></form>
        <p className="muted">{d?.only_here}</p><Problem>{act.error}</Problem>
        {blank && <div className="brand-letter"><pre>{blank}</pre><Copy text={blank} name="form" /></div>}</section>
      {d && <Panel title="Brand films" note={d.requests.length || undefined}>{d.requests.length ? <ul className="plain movie-list">{d.requests.map(r => <li key={r.id}><span className="brand-logo">{r.picture ? <img src={fileUrl(r.picture)} alt="" loading="lazy" /> : <Icon.brand />}</span>
        <div><h3><a href={`#/brand/${r.id}`}>{r.brand}{r.product && `: ${r.product}`}</a></h3><p>{r.need || r.text}</p><p className="muted">{r.steps.filter(s => s.state === 'done').length} of {r.steps.length} steps done{r.deadline && `. Needed on ${when(r.deadline)}`}</p></div>
        <a className={r.need ? 'btn btn-gold' : 'btn btn-small'} href={`#/brand/${r.id}`}>Open</a></li>)}</ul> : <Empty title="No brand film yet">Write the name of a brand above to start.</Empty>}</Panel>}
    </Page>
  )
}

function One({ id, build }: { id: string; build: boolean }) {
  const { data, error } = usePoll<Req>(`/brand/requests/${id}`, 6000)
  const options = useOptions()
  return <><a className="page-back" href={build ? `#/brand/${id}` : '#/brand'}><Icon.back />{build ? data?.brand ?? 'Request' : 'Brand studio'}</a>
    {data && options ? build ? <Builder key={data.id} r={data} o={options} /> : <Request r={data} o={options} error={error} /> : <Page title="Brand film"><Loading error={error} has={false} /></Page>}</>
}

/** The way of one brand film: only the thing he must do now is big. */
function Request({ r, o, error }: { r: Req; o: Options; error: string }) {
  const act = useAct()
  const [why, setWhy] = useState(''), [note, setNote] = useState('')
  const [letter, setLetter] = useState<{ to: string; subject: string; text: string } | null>(null)
  const url = `/brand/requests/${r.id}`, f = r.form
  const press = (what: string, body: object = {}, said = '') => void act.run(`${url}/${what}`, body, said)
  const ideas = r.ideas.options.length > 0 && r.ideas.pick === null
  const brandTurn = r.state === 'script_brand' ? 'script' : r.state === 'film_brand' ? 'final' : ''
  const facts: [string, string][] = [['Product', f.product], ['Style', o.styles.find(s => s.id === f.style)?.name ?? ''], ['Characters', r.characters.map(c => c.name).join(', ')], ['What matters', f.main_points], ['Must say', f.must_say.join(', ')], ['Never say', f.never_say.join(', ')], ['Mood', f.moods.join(', ')], ['Length', f.length ? `${f.length} seconds` : ''], ['Needed on', f.deadline ? when(f.deadline) : ''], ['Contact', [f.contact, f.email].filter(Boolean).join(', ')]]
  return (
    <Page title={f.product ? `${r.brand}: ${f.product}` : r.brand} lead="Brand film">
      <Loading error={error} has /><Problem>{act.error}</Problem>
      <Now sentence={r.text} need={r.need} then={r.next} tone={['blocked', 'story_failed'].includes(r.state) ? 'problem' : undefined}>
        {r.state === 'draft' && <a className="btn btn-gold" href={`#/story/${r.id}`}>Fill in the form</a>}
        {r.state === 'submitted' && <button className="btn btn-gold" disabled={act.busy} onClick={() => press('accept', {}, 'Accepted. The crew starts.')}>Accept and start</button>}
        {r.state === 'story_failed' && <button className="btn" disabled={act.busy} onClick={() => press('new_ideas')}>Try again</button>}
        {r.state === 'story_cast' && <><a className="btn" href="#/characters">See the character</a><button className="btn btn-gold" disabled={act.busy} onClick={() => press('start')}>Start the script</button></>}
        {['script_owner', 'film_owner', 'blocked'].includes(r.state) && r.film && <a className="btn btn-gold" href={r.film.link}>Open the film</a>}
        {r.state === 'ready_luxe' && <button className="btn btn-gold" disabled={act.busy} onClick={() => press('deliver', { how: 'posted' })}>Posted</button>}
        {r.state === 'ready_brand' && <button className="btn btn-gold" disabled={act.busy} onClick={() => press('deliver', { how: 'delivered' })}>Delivered</button>}
        {r.state === 'declined' && <button className="btn" disabled={act.busy} onClick={() => press('reopen')}>Open it again</button>}</Now>
      <div className="two"><div className="stack-20">
        {ideas && <Panel title="Choose one idea"><div className="pad"><div className="options">{r.ideas.options.map((i, n) => <div key={i.title} className="option"><strong>{i.title}</strong><span>{i.hook}</span><span className="muted">{i.story}</span><span className="muted">Ending: {i.ending}</span>{i.risk && <span className="gold-text">Careful: {i.risk}</span>}<button className="btn btn-teal" disabled={act.busy} onClick={() => press('idea', { pick: n + 1 }, 'The script is written now.')}>Use this idea</button></div>)}</div>
          <Field label="None of them? Say what is missing"><input type="text" value={note} onChange={e => setNote(e.target.value)} /></Field><button className="btn" disabled={act.busy} onClick={() => press('new_ideas', { note }, 'Three new ideas are made.')}>Show 3 others</button></div></Panel>}
        {brandTurn && <Panel title={brandTurn === 'script' ? 'Ask the brand about the script' : 'Ask the brand about the film'}><div className="pad">
          {brandTurn === 'script' && (letter ? <div className="brand-letter"><p><strong>To</strong> {letter.to}</p><p><strong>Subject</strong> {letter.subject}</p><pre>{letter.text}</pre><Copy text={letter.text} name="email" /></div> : <button className="btn" onClick={() => void get<typeof letter>(`${url}/for_the_brand`).then(setLetter, e => act.setError((e as Error).message))}>Show the email to send</button>)}
          <Answer key={r.state} r={r} what={brandTurn} act={act} /></div></Panel>}
        <Panel title="What the brand wants" note={<a className="btn btn-small" href={`#/story/${r.id}`}>Change</a>}><dl className="look brand-facts">{facts.filter(x => x[1]).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></Panel>
        <Files r={r} o={o} />
      </div><aside className="stack-20">
        <Panel title="Way of this film"><Path steps={r.steps} /></Panel>
        <Panel title="Answers of the brand" note={r.rounds.used ? `${r.rounds.used} rounds of changes` : undefined}>{r.answers.length ? <ul className="plain simple-list">{r.answers.map(a => <li key={a.id}><div>{a.what === 'final' ? 'Film' : a.what === 'script' ? 'Script' : 'Posting again'}: {a.answer === 'yes' ? 'yes' : a.answer === 'no' ? 'no' : 'changes'}<p className="muted">{a.words}</p></div><span className="muted">{when(a.at)}</span></li>)}</ul> : <p className="quiet">None yet. {r.rounds.text}</p>}</Panel>
        {r.state === 'submitted' && <Panel title="Not for us?"><div className="pad"><Field label="Why"><input type="text" value={why} onChange={e => setWhy(e.target.value)} /></Field><button className="btn btn-quiet" disabled={act.busy} onClick={() => press('decline', { why })}>Decline</button></div></Panel>}
        {!['draft', 'submitted', 'declined', 'delivered', 'posted'].includes(r.state) && <Sure label="Stop this brand film" question="Stop this film? Nothing more is made. The files are kept." yes="Stop it" onYes={() => press('decline', { why: 'stopped' })} />}
      </aside></div>
    </Page>
  )
}

function Answer({ r, what, act }: { r: Req; what: string; act: ReturnType<typeof useAct> }) {
  const [words, setWords] = useState(''), [who, setWho] = useState(r.form.contact), [only, setOnly] = useState(false)
  const mails = r.files.filter(f => f.kind === 'email'), mail = mails[mails.length - 1]
  const send = (answer: string) => void act.run(`/brand/requests/${r.id}/answer`, { what, answer, who, words, ...(answer === 'yes' ? { file_id: mail!.id } : {}), ...(what === 'final' && only ? { changes_words: false } : {}) }, 'The answer is saved.')
  return <><Field label="Who answered?"><input type="text" value={who} onChange={e => setWho(e.target.value)} /></Field>
    <div className="btns"><Upload path={`/brand/requests/${r.id}/files`} label="Upload their email" accept=".eml,.pdf,.png,.jpg,.jpeg,.txt" extra={{ kind: 'email', note: '' }} /><button className="btn btn-teal" disabled={!mail || act.busy} onClick={() => send('yes')}>They said yes</button></div>
    <p className="muted">{mail ? `Newest email: ${mail.name}` : 'A yes needs their email as proof.'}</p>
    <Field label="Or: what do they want changed?" wide><textarea rows={3} value={words} onChange={e => setWords(e.target.value)} /></Field>{what === 'final' && <Tick label="Only pictures or sound, the words stay" on={only} onChange={setOnly} />}
    <button className="btn" disabled={!words.trim() || act.busy} onClick={() => send('changes')}>Send their changes to the crew</button></>
}

function Files({ r, o }: { r: Req; o: Options }) {
  const [kind, setKind] = useState('photo'), [note, setNote] = useState('')
  const act = useAct()
  return <Panel title="Photos and papers"><div className="pad"><div className="form is-flat"><Field label="What is it?"><select value={kind} onChange={e => setKind(e.target.value)}>{o.file_kinds.filter(k => k.id !== 'email').map(k => <option key={k.id} value={k.id}>{k.name}</option>)}</select></Field><Field label="What should we know about it?"><input type="text" value={note} onChange={e => setNote(e.target.value)} /></Field></div>
    <Upload path={`/brand/requests/${r.id}/files`} label="Add a file" accept={DOCS} extra={{ kind, note }} />{r.advice.map(a => <p key={a} className="muted">{a}</p>)}<Problem>{act.error}</Problem></div>
    {r.files.length > 0 && <ul className="plain simple-list">{r.files.map(x => <li key={x.id}>{x.path && <img className="brand-thumb" src={fileUrl(x.path)} alt="" loading="lazy" />}<div><strong>{x.name}</strong><p className="muted">{x.kind_text}{x.note && `. ${x.note}`}{!x.path && !x.text_read && x.kind !== 'email' && '. The app can not read it: copy what matters into the form.'}</p></div>
      <div className="btns"><a className="btn btn-small" href={x.download}>Save</a><button className="btn btn-small btn-quiet" disabled={act.busy} onClick={() => void act.run(`/brand/requests/${r.id}/files/${x.id}/take_out`)}>Take out</button></div></li>)}</ul>}</Panel>
}

const STEPS = ['The business', 'Style', 'Characters', 'What we show', 'The story', 'Look over and submit']
const FIELD_STEP: Record<string, number> = { brand: 0, business_type: 0, contact: 0, email: 0, audience: 0, deadline: 0, style: 1, moods: 1, length: 1, language: 1, characters: 2, product: 3, main_points: 3, files: 3, story_mode: 4, story_text: 4, context: 4 }

/** Six short steps instead of one long form. Every key press is saved while it is a draft. */
function Builder({ r, o }: { r: Req; o: Options }) {
  const [step, setStep] = useState(0)
  const [f, setF] = useState<Form>(r.form)
  const [cast, setCast] = useState<string[]>(r.characters.map(c => c.id))
  const [todo, setTodo] = useState<Edit>({})
  const [saved, setSaved] = useState('')
  const act = useAct()
  const people = usePoll<{ ours: Character[]; brands: { brand: string; characters: Character[] }[] }>('/characters', 60_000).data
  const mine = people ? [...people.ours, ...(people.brands.find(b => b.brand === r.brand)?.characters ?? [])] : []
  const url = `/brand/requests/${r.id}`, draft = ['draft', 'submitted'].includes(r.state)
  const n = Object.keys(todo).length
  async function save(what: Edit = todo) {
    if (!Object.keys(what).length) return true
    const x = await act.run<{ text: string; restarts: string }>(url, what)
    if (x) { setTodo({}); setSaved(x.text); refreshAll() }
    return !!x
  }
  const set = (e: Edit) => { const { characters, brand: _b, ...form } = e; setF(o => ({ ...o, ...form })); if (characters) setCast(characters); setTodo(t => ({ ...t, ...e })); setSaved('') }
  async function to(i: number) { if (!draft || await save()) setStep(i) }
  const line = (k: 'contact' | 'email' | 'audience' | 'product' | 'place' | 'props' | 'music' | 'elements', label: string, help?: string) => <Field label={label} help={help}><input type={k === 'email' ? 'email' : 'text'} value={f[k]} onChange={e => set({ [k]: e.target.value })} onBlur={() => draft && void save()} /></Field>
  const list = (k: 'must_say' | 'never_say', label: string) => <Field label={label} help="One in each line."><textarea rows={3} value={f[k].join('\n')} onChange={e => set({ [k]: e.target.value.split('\n') })} onBlur={() => draft && void save()} /></Field>
  const long = (k: 'main_points' | 'context' | 'story_text', label: string, help = '') => <Field label={label} wide help={help}><textarea rows={5} value={f[k]} onChange={e => set({ [k]: e.target.value })} onBlur={() => draft && void save()} /></Field>
  const bad = (i: number) => r.missing.some(m => (FIELD_STEP[m.field] ?? 5) === i)
  return (
    <Page title={r.brand} lead="Story builder" side={<span className="save-note" role="status">{act.busy ? 'Saving' : n ? 'Not saved yet' : saved}</span>}>
      <ol className="plain builder-steps">{STEPS.map((s, i) => <li key={s}><button type="button" aria-current={i === step ? 'step' : undefined} onClick={() => void to(i)}><span>{i + 1}</span>{s}{bad(i) && <span className="gold-text">missing</span>}</button></li>)}</ol>
      <Problem>{act.error}</Problem>
      <Panel title={STEPS[step]!}>
        {step === 0 && <div className="form"><Field label="Kind of business"><select value={f.business_type} onChange={e => set({ business_type: e.target.value })}><option value="">Choose</option>{o.business_types.map(b => <option key={b}>{b}</option>)}</select></Field>{line('audience', 'Who should see it?')}{line('contact', 'Contact person')}{line('email', 'Their email', 'Only used so you can write to them yourself.')}<Field label="Needed on"><input type="date" value={f.deadline} onChange={e => set({ deadline: e.target.value })} /></Field></div>}
        {step === 1 && <div className="pad"><div className="options">{o.styles.map(s => <button key={s.id} type="button" className="option" aria-pressed={f.style === s.id} onClick={() => set({ style: s.id, characters: s.cast })}><strong>{s.name}</strong><span className="muted">{s.example}</span></button>)}</div>
          <p className="field-name">Mood</p><div className="ticks">{o.moods.map(m => <Tick key={m} label={m} on={f.moods.includes(m)} onChange={v => set({ moods: v ? [...f.moods, m] : f.moods.filter(x => x !== m) })} />)}</div>
          <p className="field-name">Length</p><Choice label="Length" value={String(f.length)} options={o.lengths.map(l => [String(l), `${l} seconds`])} onChange={v => set({ length: +v })} /><p className="muted">{o.language_note}</p></div>}
        {step === 2 && <div className="pad"><ul className="plain characters-tiles">{mine.map(c => <li key={c.id}><button type="button" aria-pressed={cast.includes(c.id)} onClick={() => set({ characters: cast.includes(c.id) ? cast.filter(x => x !== c.id) : [...cast, c.id] })}>{c.picture ? <img src={fileUrl(c.picture)} alt="" loading="lazy" /> : <span className="characters-none">No sheet yet</span>}<strong>{c.name}</strong><span className={c.usable ? 'good-text' : 'gold-text'}>{c.usable ? 'Ready to use' : c.need}</span></button></li>)}</ul>
          <NewCharacter r={r} act={act} added={id => { const all = [...cast, id]; set({ characters: all }); void save({ ...todo, characters: all }) }} /></div>}
        {step === 3 && <div className="form">{line('product', 'Product')}{line('place', 'Where does it happen?')}{long('main_points', 'What matters about the product', 'Only facts the brand can prove. The script says nothing else about it.')}{line('props', 'Things in the picture')}{line('elements', 'Colours, signs, anything else')}{line('music', 'Music')}{list('must_say', 'Must be said')}{list('never_say', 'Must not be said')}</div>}
        {step === 4 && <div className="pad"><div className="options">{o.story_modes.map(m => <button key={m.id} type="button" className="option" aria-pressed={f.story_mode === m.id} onClick={() => set({ story_mode: m.id })}><strong>{m.name}</strong>{m.note && <span className="muted">{m.note}</span>}</button>)}</div>{f.story_mode !== 'ours' && long('story_text', "The brand's story")}{long('context', 'What should people feel or remember?')}</div>}
        {step === 5 && <div className="pad">{r.missing.length > 0 && <ul className="plain">{r.missing.map(m => <li key={m.text}><button className="btn btn-small" onClick={() => void to(FIELD_STEP[m.field] ?? 0)}>{m.text}</button></li>)}</ul>}
          <Tick label="The brand allows us to post it again every 10 days" on={f.rerelease} onChange={v => set({ rerelease: v })} />
          <p className="field-name">Who posts the film?</p><Choice label="Who posts" value={f.posted_by} options={[['luxe', 'LUXE STUDIOS'], ['brand', 'The brand']]} onChange={v => set({ posted_by: v })} />
          {!r.missing.length && <p>Everything needed is here. After you accept it, the crew {f.story_mode === 'theirs' ? "writes the script from the brand's story" : 'makes three ideas for you to choose from'}.</p>}</div>}
        <div className="pad builder-foot"><div className="btns">{step > 0 && <button className="btn btn-quiet" onClick={() => void to(step - 1)}>Back</button>}
          {!draft && n > 0 && <Sure kind="btn btn-gold" label="Save the changes" question="A change of the content makes a new script, and both yeses are needed again. Nothing old is deleted." yes="Save" busy={act.busy} onYes={() => void save()} />}
          {step < 5 ? <button className="btn btn-teal" disabled={act.busy} onClick={() => void to(step + 1)}>Next: {STEPS[step + 1]}</button>
            : r.state === 'draft' && <button className="btn btn-teal" disabled={act.busy || r.missing.length > 0} onClick={() => void save().then(async ok => { if (ok && await act.run(`${url}/submit`, {}, 'The request is submitted.')) go(`brand/${r.id}`) })}>Submit</button>}</div></div>
      </Panel>
      {step === 3 && <div className="section-gap"><Files r={r} o={o} /></div>}
    </Page>
  )
}

function NewCharacter({ r, act, added }: { r: Req; act: ReturnType<typeof useAct>; added: (id: string) => void }) {
  const [open, setOpen] = useState(false), [c, setC] = useState({ name: '', nature: '', look: '', wants: '' })
  const brands = usePoll<{ brands: { id: number; name: string }[] }>('/brand/requests', 60_000).data?.brands
  if (!open) return <button type="button" className="btn" onClick={() => setOpen(true)}>Make a new character for this brand</button>
  const text = (k: keyof typeof c, label: string) => <Field label={label}><input type="text" value={c[k]} onChange={e => setC({ ...c, [k]: e.target.value })} /></Field>
  return <div className="box pad"><div className="form is-flat">{text('name', 'Name')}{text('nature', 'Nature, for example cheeky')}{text('look', 'How it looks')}{text('wants', 'What it always wants')}</div>
    <p className="muted">Its character sheet needs your yes on the Characters page before a film can use it.</p>
    <div className="btns"><button type="button" className="btn btn-teal" disabled={act.busy || !c.name.trim() || !c.nature.trim() || !c.look.trim()} onClick={() => void act.run<Character>('/characters', { brand_id: brands?.find(b => b.name === r.brand)?.id, ...c }).then(x => { if (x) { setOpen(false); added(x.id) } })}>Add the character</button><button type="button" className="btn btn-quiet" onClick={() => setOpen(false)}>Cancel</button></div></div>
}
