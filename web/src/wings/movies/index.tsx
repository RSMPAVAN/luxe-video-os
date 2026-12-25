import { useEffect, useRef, useState } from 'react'
import { fileUrl, post } from '../../api'
import { when } from '../../format'
import { go, refreshAll, usePoll } from '../../hooks'
import { Icon } from '../../icons'
import { Choice, Empty, Fold, Loading, Page, Panel, Problem } from '../../parts'
import { Field, Now, Path, Sure, Upload, useAct, useDraft, type PathStep } from '../kit'
import './style.css'

interface Level { id: string; name: string; te: string; meaning: string }
interface Point { group: string; point: string; tone: string; counts: boolean; sources: { name: string; kind: string; link: string }[] }
interface Movie {
  id: number; kind: 'friday' | 'sunday'; title: string; title_te: string; language: string; language_name: string; release_date: string | null; director: string; cast: string; runtime: string; about: string; angle: string
  links: { title: string; link: string }[]; picked: boolean; picked_by: string | null; mode: string; mode_name: string; can_switch: boolean; level: string | null; level_name: string; state: string; sentence: string
  steps: PathStep[]; needs: { what: string; link: string } | null; next: { what: string; at: number | null } | null; release_at: number | null
  talk: { at: number; level_name: string; sources: number; liked: number; mixed: number; disliked: number; points: Point[]; failed: string[] } | null
  second_look: { same: boolean; sentence: string } | null; films: { id: number; mode_name: string; title: string; status: string }[]; pictures: { id: number; kind: string; path: string; credit: string }[]
}
interface Week { week: { friday: string; script_at: number; release_at: number; starts_alone: boolean; first_day: string }; research: { state: string; sentence: string }; movies: Movie[]; sunday: { day: string; release_at: number; movie: Movie | null; later: Movie[] }; earlier: Movie[]; levels: Level[]; languages: Record<string, string> }

export function Movies({ id }: { id?: string }) { return id ? <One id={id} /> : <All /> }

function All() {
  const { data: d, error } = usePoll<Week>('/movies', 8000)
  const act = useAct()
  const [title, setTitle] = useState('')
  const [language, setLanguage] = useState('te')
  async function add() { const m = await act.run<Movie>('/movies', { title, language, kind: 'friday' }); if (m) { setTitle(''); go(`movies/${m.id}`) } }
  return (
    <Page title="Movies" lead="A video on Friday about a new movie, and one on Sunday about a great older movie. You choose the movie and whose opinion it uses."
      side={<button className="btn" disabled={act.busy || d?.research.state === 'now'} onClick={() => void act.run('/movies/find', {}, 'The studio looks for this week\'s releases.')}>Search the releases now</button>}>
      <Loading error={error} has={!!d} /><Problem>{act.error}</Problem>
      {d && <div className="stack-20">
        <Panel title={`Friday, ${when(d.week.friday)}`} note={`Planned for ${when(d.week.release_at)}`}>
          <p className="quiet">{d.research.sentence}{!d.week.starts_alone && ` The first video starts by itself after ${when(d.week.first_day)}.`}</p>
          {d.movies.length ? <ul className="plain movie-list">{d.movies.map(m => <Row key={m.id} m={m} />)}</ul> : <Empty title="No releases yet">Search now, or add a movie yourself below.</Empty>}
          <form className="movie-add" onSubmit={e => { e.preventDefault(); void add() }}>
            <Field label="Add a movie yourself"><input type="text" value={title} onChange={e => setTitle(e.target.value)} placeholder="Name of the movie" /></Field>
            <Field label="Language"><select value={language} onChange={e => setLanguage(e.target.value)}>{Object.entries(d.languages).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
            <button className="btn" disabled={act.busy || !title.trim()}>Add</button></form>
        </Panel>
        <Panel title={`Sunday special, ${when(d.sunday.day)}`} note={`Planned for ${when(d.sunday.release_at)}`}>
          {d.sunday.movie ? <ul className="plain movie-list"><Row m={d.sunday.movie} /></ul> : <p className="quiet">No movie is chosen for this Sunday.</p>}
          {d.sunday.later.length > 0 && <Fold title="Later Sundays" note={String(d.sunday.later.length)}><ul className="plain simple-list">{d.sunday.later.map(m => <li key={m.id}><div><h3><a href={`#/movies/${m.id}`}>{m.title}</a></h3><p className="muted">{m.angle || m.about}</p></div><button className="btn btn-small" disabled={act.busy} onClick={() => void act.run(`/movies/${m.id}/sunday`, {}, `${m.title} is next.`)}>Make it next</button></li>)}</ul></Fold>}
        </Panel>
        <Panel title="Eela Meter" note="ఈల మీటర్"><ul className="plain meter-list">{d.levels.map(l => <li key={l.id}><strong lang="te">{l.te}</strong><span>{l.name}</span><span className="muted">{l.meaning}</span></li>)}</ul></Panel>
        {d.earlier.length > 0 && <Panel title="Earlier movies"><ul className="plain movie-list">{d.earlier.map(m => <Row key={m.id} m={m} />)}</ul></Panel>}
      </div>}
    </Page>
  )
}

const poster = (m: Movie) => m.pictures.find(p => p.kind === 'poster')
function Row({ m }: { m: Movie }) {
  const p = poster(m)
  return <li><span className="movie-poster">{p ? <img src={fileUrl(p.path)} alt="" loading="lazy" /> : <Icon.film />}</span>
    <div><h3><a href={`#/movies/${m.id}`}>{m.title}</a></h3><p className="muted">{[m.language_name, m.director && `by ${m.director}`, m.release_date && `in theatres ${when(m.release_date)}`].filter(Boolean).join(', ')}</p><p>{m.needs?.what ?? m.sentence}</p></div>
    <div className="movie-side">{m.picked && m.state !== 'listed' && <span className="status is-good">{m.mode_name}</span>}{m.level_name && <span className="muted">{m.level_name}</span>}</div></li>
}

function One({ id }: { id: string }) {
  const { data: m, error } = usePoll<Movie>(`/movies/${id}`, 6000)
  return <><a className="page-back" href="#/movies"><Icon.back />Movies</a>{m ? <Detail key={m.id} m={m} error={error} /> : <Page title="Movie"><Loading error={error} has={false} /></Page>}</>
}

const startable = ['listed', 'planned', 'blocked']
function Detail({ m, error }: { m: Movie; error: string }) {
  const act = useAct()
  const { form: f, set, note, error: unsaved } = useDraft({ title_te: m.title_te, director: m.director, cast: m.cast, runtime: m.runtime, about: m.about, angle: m.angle }, `/movies/${m.id}`)
  const [credit, setCredit] = useState(''), [source, setSource] = useState(''), [kind, setKind] = useState<'poster' | 'still'>('poster')
  const line = (key: keyof typeof f, label: string, help?: string) => <Field label={label} help={help}><input type="text" value={f[key]} onChange={e => set(key, e.target.value)} /></Field>
  const used = m.talk?.points.filter(p => p.counts) ?? [], few = m.talk?.points.filter(p => !p.counts) ?? []
  return (
    <Page title={m.title} lead={[m.language_name, m.release_date && `in theatres ${when(m.release_date)}`].filter(Boolean).join(', ')} side={<span className="save-note" role="status">{note}</span>}>
      <Loading error={error} has /><Problem>{act.error || unsaved}</Problem>
      <Now sentence={m.sentence} need={m.needs?.what} then={m.next && <>{m.next.what}{m.next.at ? ` ${when(m.next.at)}.` : ''}</>} tone={m.state === 'blocked' ? 'problem' : undefined}>
        {m.needs?.link && !m.needs.link.startsWith(`#/movies/${m.id}`) && <a className="btn btn-gold" href={m.needs.link}>Open</a>}
        {!m.picked && <button className="btn btn-teal" disabled={act.busy} onClick={() => void act.run(`/movies/${m.id}`, { picked: true }, 'This movie gets the video.')}>Make the video about this movie</button>}
        {m.picked && m.mode !== 'mine' && startable.includes(m.state) && <button className="btn" disabled={act.busy} onClick={() => void act.run(`/movies/${m.id}/start`, {}, 'The crew starts now.')}>Start now</button>}
      </Now>
      {m.second_look && !m.second_look.same && <div className="note-box is-watch"><p>{m.second_look.sentence}</p><Sure kind="btn" label="Use the new talk" question="Write the script again from the newest talk? It comes back for your yes." yes="Write it again" busy={act.busy} onYes={() => void act.run(`/movies/${m.id}/new_talk`)} /></div>}
      <div className="two"><div className="stack-20">
        {m.kind === 'friday' && <Panel title="Whose opinion?"><div className="pad">
          <Choice label="Whose opinion" value={m.mode} options={[['public', 'Public Talk'], ['mine', 'My Review']]} onChange={v => { if (m.can_switch && v !== m.mode) void act.run(`/movies/${m.id}`, { mode: v }) }} />
          <p className="muted">{!m.can_switch ? 'The script is already made, so this can not be changed for that video. Your own review becomes a second video.' : m.mode === 'mine' ? 'Only what you say is used. It starts when you submit your review.' : 'What at least three different sources say. The crew never adds its own opinion.'}</p>
          <a className={m.mode === 'mine' ? 'btn btn-teal' : 'btn'} href={`#/review/${m.id}`}>Add my review</a></div></Panel>}
        {m.talk && <Panel title="What people say" note={`${m.talk.sources} sources, ${when(m.talk.at)}`}><div className="pad">
          <p>{m.talk.level_name}. {m.talk.liked} liked it, {m.talk.mixed} were unsure, {m.talk.disliked} did not like it.</p></div>
          <Points list={used} />{few.length > 0 && <Fold title="Not used: fewer than three sources" note={String(few.length)}><Points list={few} /></Fold>}
          {m.talk.failed.length > 0 && <p className="quiet">{m.talk.failed.join('. ')}.</p>}</Panel>}
        <Panel title="About the movie"><div className="form">
          {line('title_te', 'Name in Telugu')}{line('director', 'Director')}{line('cast', 'Actors')}{line('runtime', 'Length')}
          <Field label="Story, without spoilers" wide><textarea rows={3} value={f.about} onChange={e => set('about', e.target.value)} /></Field>
          {m.kind === 'sunday' && <Field label="What the special tells" wide><textarea rows={3} value={f.angle} onChange={e => set('angle', e.target.value)} /></Field>}</div>
          {m.links.length > 0 && <Fold title="Where this comes from" note={String(m.links.length)}><ul className="plain">{m.links.map(l => <li key={l.link}><a href={l.link} target="_blank" rel="noreferrer">{l.title}</a></li>)}</ul></Fold>}</Panel>
      </div><aside className="stack-20">
        <Panel title="Way of this video"><Path steps={m.steps} />{m.films.length > 0 && <ul className="plain simple-list">{m.films.map(x => <li key={x.id}><a href={`#/film/${x.id}`}>{x.title}</a></li>)}</ul>}</Panel>
        <Panel title="Pictures of the movie"><div className="pad">
          <p className="muted">Only posters and stills the makers released themselves. Name them and give the page.</p>
          {m.pictures.length > 0 && <div className="movie-pictures">{m.pictures.map(p => <figure key={p.id}><img src={fileUrl(p.path)} alt={p.kind === 'poster' ? 'Poster' : 'Still'} loading="lazy" /><figcaption className="muted">{p.credit}</figcaption></figure>)}</div>}
          <Choice label="Kind of picture" value={kind} options={[['poster', 'Poster'], ['still', 'Still']]} onChange={setKind} />
          <Field label="Made by"><input type="text" value={credit} onChange={e => setCredit(e.target.value)} /></Field>
          <Field label="Link to their page"><input type="url" value={source} onChange={e => setSource(e.target.value)} /></Field>
          {credit.trim() && source.trim() ? <Upload path={`/movies/${m.id}/pictures`} label="Add the picture" accept=".png,.jpg,.jpeg" extra={{ kind, credit, source }} /> : <button className="btn" disabled>Add the picture</button>}</div></Panel>
      </aside></div>
    </Page>
  )
}
const Points = ({ list }: { list: Point[] }) => <ul className="plain simple-list">{list.map((p, i) => <li key={i}><div><p><strong>{p.group}</strong> {p.point}</p><p className="muted">{p.sources.map((s, n) => <span key={s.link}>{n ? ', ' : ''}<a href={s.link} target="_blank" rel="noreferrer">{s.name}</a></span>)}</p></div><span className="muted">{p.tone === 'good' ? 'Liked' : p.tone === 'bad' ? 'Not liked' : 'Mixed'}</span></li>)}</ul>

interface Review { text: string; heard: string; voice: string | null; voice_state: string; voice_sentence: string; taps: Record<string, string>; level: string | null; submitted: number | null }
interface ReviewPage { movie: Movie; review: Review | null; message: string; film_id?: number; levels: Level[]; limits: { types: string[]; mb: number; seconds: number }; taps: { id: string; name: string; choices: { id: string; name: string }[] }[] }

export function AddReview({ id }: { id?: string }) { return id ? <Load id={id} /> : <Pick /> }

/** "Add my review" without a movie: he names it first. */
function Pick() {
  const { data } = usePoll<Week>('/movies', 60_000)
  const act = useAct()
  const [title, setTitle] = useState('')
  return <Page title="Add my review" lead="Which movie did you watch?"><Panel title="This week"><ul className="plain simple-list">{(data?.movies ?? []).map(m => <li key={m.id}><a href={`#/review/${m.id}`}>{m.title}</a><span className="muted">{m.language_name}</span></li>)}</ul>
    <form className="movie-add" onSubmit={e => { e.preventDefault(); void act.run<Movie>('/movies', { title }).then(m => m && go(`review/${m.id}`)) }}><Field label="Another movie"><input type="text" value={title} onChange={e => setTitle(e.target.value)} /></Field><button className="btn" disabled={act.busy || !title.trim()}>Go on</button></form><Problem>{act.error}</Problem></Panel></Page>
}
function Load({ id }: { id: string }) {
  const { data, error } = usePoll<ReviewPage>(`/reviews/${id}`, 4000)
  return <><a className="page-back" href={`#/movies/${id}`}><Icon.back />{data?.movie.title ?? 'Movie'}</a>{data ? <Write key={data.movie.id} d={data} id={id} error={error} /> : <Page title="Add my review"><Loading error={error} has={false} /></Page>}</>
}

function Write({ d, id, error }: { d: ReviewPage; id: string; error: string }) {
  const r = d.review
  const { form: f, set, save, note, error: unsaved } = useDraft({ text: r?.text ?? '', taps: r?.taps ?? {}, level: r?.level ?? '' }, `/reviews/${id}`)
  const [sent, setSent] = useState<ReviewPage | null>(null)
  const act = useAct()
  const heard = r?.heard ?? ''
  const filled = useRef(!!f.text)
  useEffect(() => { if (!filled.current && heard) { filled.current = true; if (!f.text) set('text', r?.text || heard) } })
  if (sent || r?.submitted) return <Page title={`My review: ${d.movie.title}`}><Now sentence={sent?.message || 'Your review is submitted.'} then={d.movie.sentence}>{(sent?.film_id || d.movie.films[0]) && <a className="btn btn-teal" href={`#/film/${sent?.film_id ?? d.movie.films[0]!.id}`}>Open the video</a>}</Now><Panel title="What you said"><p className="pad review-said">{r?.text || f.text}</p></Panel></Page>
  async function submit() { if (await save()) { const x = await act.run<ReviewPage>(`/reviews/${id}/submit`, f); if (x) setSent(x) } }
  return (
    <Page title={`My review: ${d.movie.title}`} lead="Say what you felt. The script uses your opinion only, in your words." side={<span className="save-note" role="status">{note}</span>}>
      <Loading error={error} has /><Problem>{unsaved}</Problem>
      <div className="two"><div className="stack-20">
        <Panel title="1. Say it or type it"><div className="pad">
          <Recorder id={id} limits={d.limits} />
          {r && r.voice_state !== 'none' && <p className={r.voice_state === 'failed' ? 'problem' : 'muted'} role="status">{r.voice_sentence}</p>}
          {r?.voice && <audio controls src={fileUrl(r.voice)} aria-label="Your voice note" />}
          <Field label="Your review" wide help="Read it before you submit. These words are used."><textarea rows={9} value={f.text} onChange={e => { filled.current = true; set('text', e.target.value) }} /></Field>
          {heard && f.text && heard !== f.text && <Fold title="What the Mac heard"><p>{heard}</p><button className="btn btn-small" onClick={() => set('text', heard)}>Use this text</button></Fold>}</div></Panel>
        <Panel title="2. Details, if you like"><div className="review-taps">{d.taps.map(t => t.choices.length ? <div key={t.id}><span className="field-name">{t.name}</span><Choice label={t.name} value={f.taps[t.id] ?? ''} options={t.choices.map(c => [c.id, c.name])} onChange={v => { const { [t.id]: old, ...rest } = f.taps; set('taps', old === v ? rest : { ...rest, [t.id]: v }) }} /></div>
          : <Field key={t.id} label={t.name}><input type="text" maxLength={200} value={f.taps[t.id] ?? ''} onChange={e => set('taps', { ...f.taps, [t.id]: e.target.value })} /></Field>)}</div></Panel>
      </div><aside className="stack-20">
        <Panel title="3. Eela Meter"><div className="review-levels" role="radiogroup" aria-label="Eela Meter">{d.levels.map(l => <button key={l.id} type="button" role="radio" aria-checked={f.level === l.id} onClick={() => set('level', l.id)}><strong lang="te">{l.te}</strong><span className="muted">{l.meaning}</span></button>)}</div></Panel>
        <Panel title="Ready?"><div className="pad"><button className="btn btn-teal" disabled={act.busy || !f.text.trim() || !f.level || r?.voice_state === 'queued'} onClick={() => void submit()}>Submit my review</button><p className="muted">{!f.text.trim() ? 'Say or type your review first.' : !f.level ? 'Choose the Eela Meter level.' : 'The script comes to you for approval.'}</p><Problem>{act.error}</Problem></div></Panel>
      </aside></div>
    </Page>
  )
}

function Recorder({ id, limits }: { id: string; limits: ReviewPage['limits'] }) {
  const [on, setOn] = useState(false), [sec, setSec] = useState(0), [busy, setBusy] = useState(false), [error, setError] = useState('')
  const rec = useRef<MediaRecorder | null>(null)
  useEffect(() => { if (!on) return; const t = setInterval(() => setSec(s => s + 1), 1000); return () => clearInterval(t) }, [on])
  useEffect(() => { if (sec >= limits.seconds) rec.current?.stop() }, [sec, limits.seconds])
  useEffect(() => () => { if (rec.current?.state === 'recording') rec.current.stop() }, [])
  async function start() {
    setError('')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true }), parts: Blob[] = [], r = new MediaRecorder(stream)
      r.ondataavailable = e => parts.push(e.data)
      r.onstop = async () => {
        stream.getTracks().forEach(t => t.stop()); setOn(false); setBusy(true)
        const mp4 = r.mimeType.includes('mp4'), form = new FormData()
        form.append('file', new Blob(parts, { type: r.mimeType }), mp4 ? 'note.m4a' : 'note.webm')
        try { await post(`/reviews/${id}/voice`, form); refreshAll() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
      }
      rec.current = r; r.start(); setSec(0); setOn(true)
    } catch { setError('The microphone is not open for this page. Allow it in the browser, or add a voice file.') }
  }
  return <div className="recorder"><button type="button" className={on ? 'btn btn-red' : 'btn btn-teal'} disabled={busy} onClick={() => on ? rec.current?.stop() : void start()}>{on ? 'Stop and save' : busy ? 'Saving' : 'Record a voice note'}</button>
    {on ? <span role="timer">{Math.floor(sec / 60)}:{String(sec % 60).padStart(2, '0')}</span> : <Upload path={`/reviews/${id}/voice`} label="Add a voice file" accept={limits.types.join(',')} />}<Problem>{error}</Problem></div>
}
