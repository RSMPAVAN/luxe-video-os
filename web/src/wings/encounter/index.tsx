import { useState } from 'react'
import { get } from '../../api'
import { when } from '../../format'
import { go, usePoll } from '../../hooks'
import { Icon } from '../../icons'
import { Empty, Fold, Loading, Page, Panel, Problem, Tabs, Tick } from '../../parts'
import { Copy, Field, Now, Path, Sure, Upload, useAct, useDraft, type PathStep } from '../kit'
import './style.css'

const TABS: [string, string][] = [['encounter', 'Episodes'], ['permission', 'Guest permission']]
interface Person { id: number; name: string; field: string; who: string; living: boolean; died: string; died_source: string }
type Next = { what: string; who: string; date: string } | null
interface WeekCard { id: string; sunday: string; release_at: string; title: string; now: string; needs: { what: string; link: string } | null; next: Next; note: string; trouble: string; guest: Person | null; done: number; total: number }
interface Guest extends Person { why: string; picked: boolean; warning: string; topics: { title: string; question: string; sources: { title: string; link: string; kind: string }[] }[] }
interface Look { id: number; status: string; comment: string; careful: string; face: { age: string; notes: string; references: { what: string; link: string; licence: string; free: boolean }[] }; outfit: { guest: string; why: string; nithya: string }; voice: { use: string; recording: { found: boolean; title: string; link: string; licence: string }; designed: { description: string; way_of_speaking: string; region: string; age: string }; why: string } }
interface Week extends WeekCard { what: string; steps: PathStep[]; can_retry: boolean; searching: boolean; can_ask_others: boolean; can_change_guest: boolean; guests: Guest[]; film: { id: number; stopped: string; link: string } | null; look: Look | null; permission: { status_text: string; missing: string; link: string } | null }

const Next = ({ n }: { n: Next }) => n ? <>Next: {n.what}{n.date && `, ${when(n.date)}`}.</> : null

export function Encounter({ id }: { id?: string }) { return id ? <OneWeek id={id} /> : <Weeks /> }

function Weeks() {
  const { data: d, error } = usePoll<{ this_week: string; can_prepare: string[]; weeks: WeekCard[]; kept: { id: number; name: string; link: string }[] }>('/encounter', 10_000)
  const act = useAct()
  return (
    <Page title="The Encounter" lead="Every Sunday at 10 Nithya talks with one famous person. You choose the guest, the script, the look and the finished film.">
      <Tabs label="The Encounter" here="encounter" tabs={TABS} /><Loading error={error} has={!!d} /><Problem>{act.error}</Problem>
      {d && <div className="stack-20">
        <Panel title="Episodes">{d.weeks.length ? <ul className="plain simple-list">{d.weeks.map(w => <li key={w.id}><div><h3><a href={`#/encounter/${w.id}`}>{w.title}</a></h3><p>{w.needs?.what ?? w.now}</p><p className="muted">Sunday, {when(w.sunday)}. {w.done} of {w.total} steps done.</p>{w.trouble && <p className="problem-text">{w.trouble}</p>}</div>{w.needs ? <a className="btn btn-gold" href={w.needs.link}>Open</a> : <a className="btn btn-small" href={`#/encounter/${w.id}`}>Open</a>}</li>)}</ul>
          : <Empty title="No episode yet">Every Monday five guests are found for the Sunday after. You can also start a week now.</Empty>}</Panel>
        {d.can_prepare.length > 0 && <Panel title="Start a week early"><ul className="plain simple-list">{d.can_prepare.map(w => <li key={w}><span>Week from {when(w)}</span><button className="btn btn-small" disabled={act.busy} onClick={() => void act.run(`/encounter/${w}/prepare`, { wish: '' }, 'Five guests are being searched.').then(r => r && go(`encounter/${w}`))}>Find five guests</button></li>)}</ul></Panel>}
        {d.kept.length > 0 && <Panel title="Guests kept for later"><ul className="plain simple-list">{d.kept.map(k => <li key={k.id}><a href={k.link}>{k.name}</a><span className="muted">The script is finished</span></li>)}</ul></Panel>}
      </div>}
    </Page>
  )
}

function OneWeek({ id }: { id: string }) {
  const { data: w, error } = usePoll<Week>(`/encounter/${id}`, 6000)
  const act = useAct()
  const [wish, setWish] = useState('')
  const [comment, setComment] = useState('')
  const [change, setChange] = useState(false)
  if (!w) return <><a className="page-back" href="#/encounter"><Icon.back />The Encounter</a><Page title="Episode"><Loading error={error} has={false} /></Page></>
  const press = (what: string, body: object = {}, said = '') => void act.run(`/encounter/${id}/${what}`, body, said)
  const choosing = !w.guest || change
  const look = w.look
  return (
    <><a className="page-back" href="#/encounter"><Icon.back />The Encounter</a>
      <Page title={w.title} lead={`Sunday, ${when(w.sunday)}`}>
        <Loading error={error} has /><Problem>{act.error}</Problem>
        {w.note && <div className="note-box is-watch"><p>{w.note}</p><button className="btn btn-small" onClick={() => press('seen')}>I have read it</button></div>}
        <Now sentence={w.now} need={w.needs?.what} then={<Next n={w.next} />} tone={w.trouble ? 'problem' : undefined}>
          {w.needs && w.needs.link !== `#/encounter/${id}` && <a className="btn btn-gold" href={w.needs.link}>Open</a>}{w.can_retry && <button className="btn" disabled={act.busy} onClick={() => press('retry')}>Try again</button>}</Now>
        {w.trouble && !w.now.includes(w.trouble.replace(/\.$/, '')) && w.needs?.what !== w.trouble && !w.needs?.what.includes(w.trouble) && <Problem>{w.trouble}</Problem>}
        <div className="two"><div className="stack-20">
          {choosing && <Panel title={w.searching ? 'Five guests are being searched' : 'Choose one guest'}>
            {w.searching && <p className="quiet">This takes some minutes. You can leave the page.</p>}
            <ul className="plain guest-list">{w.guests.map(g => <li key={g.id}><div className="guest-head"><div><h3>{g.name}</h3><p className="muted">{g.who}. {g.living ? 'Living: must agree by email first.' : `Died ${g.died.slice(0, 4)}.`}</p></div>
              {g.picked ? <span className="status is-good">Chosen</span> : <button className="btn btn-teal" disabled={act.busy} onClick={() => { press('pick', { guest_id: g.id }, `${g.name} is the guest.`); setChange(false) }}>Choose</button>}</div>
              <p>{g.why}</p>{g.warning && <p className="note-box is-watch">{g.warning}</p>}
              <Fold title="Five topics with sources" note={String(g.topics.length)}><ol>{g.topics.map(t => <li key={t.title}><strong>{t.title}</strong><p>{t.question}</p><p className="muted">{t.sources.map((s, i) => <span key={s.link}>{i ? ', ' : ''}<a href={s.link} target="_blank" rel="noreferrer">{s.title}</a></span>)}</p></li>)}</ol>
                {!g.living && <><p className="muted">Proof of death: <a href={g.died_source} target="_blank" rel="noreferrer">source</a></p><Sure label="This person is alive" question={`Is ${g.name} alive? Then a written yes is needed. This can not be taken back.`} yes="Yes, alive" onYes={() => press('living', { guest_id: g.id })} /></>}</Fold></li>)}</ul>
            {w.can_ask_others && !w.searching && <form className="movie-add" onSubmit={e => { e.preventDefault(); press('prepare', { wish }, 'Five others are being searched.') }}><Field label="None of them? Say what you want"><input type="text" value={wish} placeholder="For example: more women, or a scientist" onChange={e => setWish(e.target.value)} /></Field><button className="btn" disabled={act.busy}>Find five others</button></form>}</Panel>}
          {w.guest && !change && <Panel title="The guest" note={w.can_change_guest && <button className="btn btn-small" onClick={() => setChange(true)}>Change the guest</button>}><div className="pad"><h3>{w.guest.name}</h3><p className="muted">{w.guest.who}</p>{w.film && <a className="btn" href={w.film.link}>Open the film</a>}</div></Panel>}
          {look && <Panel title="Face, outfit and voice" note={look.status === 'approved' ? 'Approved' : 'Plan'}><div className="pad">
            {look.careful && <p className="note-box is-watch">{look.careful}</p>}
            <dl className="look"><dt>Face</dt><dd>{look.face.age && `Age ${look.face.age}. `}{look.face.notes}<Refs list={look.face.references} /></dd><dt>Outfit</dt><dd>{look.outfit.guest}. {look.outfit.why}<br />Nithya: {look.outfit.nithya}</dd>
              <dt>Voice</dt><dd>{look.voice.use === 'recording' ? <>From an old recording: <a href={look.voice.recording.link} target="_blank" rel="noreferrer">{look.voice.recording.title}</a> ({look.voice.recording.licence})</> : <>A new voice: {look.voice.designed.description}</>}<br /><span className="muted">{look.voice.why}</span></dd></dl>
            {look.status === 'waiting' && <><Field label="What should change?" wide><textarea rows={2} value={comment} onChange={e => setComment(e.target.value)} /></Field><div className="btns"><button className="btn btn-teal" disabled={act.busy} onClick={() => press('look', { look_id: look.id, decision: 'approve' }, 'The plan is approved.')}>Approve the plan</button><button className="btn" disabled={act.busy || !comment.trim()} onClick={() => press('look', { look_id: look.id, decision: 'rework', comment }, 'Your comment is sent.')}>Send back with my comment</button></div></>}</div></Panel>}
        </div><aside className="stack-20"><Panel title="Way of this episode"><Path steps={w.steps} /></Panel>
          {w.permission && <Panel title="Guest permission"><div className="pad"><p>{w.permission.status_text}</p><p className="muted">{w.permission.missing}</p><a className="btn" href={w.permission.link}>Open</a></div></Panel>}</aside></div>
      </Page></>
  )
}
const Refs = ({ list }: { list: Look['face']['references'] }) => <ul>{list.map(r => <li key={r.link}><a href={r.link} target="_blank" rel="noreferrer">{r.what}</a> <span className="muted">{r.licence}</span></li>)}</ul>

interface Agreed { face: boolean; voice: boolean; script: boolean; rereleases: boolean; platforms: string[] }
interface Evidence { id: number; name: string; type: string; sender: string; at: number; used: boolean; old: boolean; matches: boolean; url: string }
interface Permit { guest: Person; film_id: number | null; contact: string; email: string; status: string; status_text: string; agreed: Agreed; valid_until: string; steps: PathStep[]; blocked: string; blocked_rerelease: string; needs: string; next: string; email_ready: boolean; email_why_not: string; evidence: Evidence[]; last_look: { ask: boolean; version_id: number | null; answer: string; words: string }; history: { id: number; at: number; by: string; what: string }[] }

export function Permission({ id }: { id?: string }) { return id ? <LoadPermit id={id} /> : <Permits /> }
function Permits() {
  const { data, error } = usePoll<{ what: string; guests: { guest: Person; status: string; status_text: string; needs: string; blocked: string }[] }>('/permission', 10_000)
  return <Page title="Guest permission" lead={data?.what}><Tabs label="The Encounter" here="permission" tabs={TABS} /><Loading error={error} has={!!data} />
    {data && <Panel title="Living guests">{data.guests.length ? <ul className="plain simple-list">{data.guests.map(g => <li key={g.guest.id}><div><h3><a href={`#/permission/${g.guest.id}`}>{g.guest.name}</a></h3><p>{g.needs || g.blocked}</p></div><span className={`status ${g.status === 'approved' ? 'is-good' : g.status === 'rejected' ? 'is-problem' : 'is-waiting'}`}>{g.status_text}</span></li>)}</ul> : <Empty title="No living guest">When you choose a living guest, their permission is followed here.</Empty>}</Panel>}</Page>
}
function LoadPermit({ id }: { id: string }) {
  const { data, error } = usePoll<Permit>(`/permission/${id}`, 8000)
  return <><a className="page-back" href="#/permission"><Icon.back />Guest permission</a>{data ? <OnePermit key={data.guest.id} p={data} id={id} error={error} /> : <Page title="Guest permission"><Loading error={error} has={false} /></Page>}</>
}

const PLACES: [string, string][] = [['instagram', 'Instagram'], ['youtube', 'YouTube'], ['facebook', 'Facebook'], ['x', 'X']]
function OnePermit({ p, id, error }: { p: Permit; id: string; error: string }) {
  const { form: f, set, save, note, error: unsaved } = useDraft({ contact: p.contact, email: p.email, agreed: p.agreed, valid_until: p.valid_until }, `/permission/${id}`)
  const act = useAct()
  const [mail, setMail] = useState<{ to: string; subject: string; body: string } | null>(null)
  const [bad, setBad] = useState('')
  const [sender, setSender] = useState(''), [clear, setClear] = useState(false), [words, setWords] = useState('')
  const [read, setRead] = useState<{ id: number; text: string } | null>(null)
  const url = `/permission/${id}`
  const agree = (k: 'face' | 'voice' | 'script' | 'rereleases', label: string) => <Tick label={label} on={f.agreed[k]} onChange={v => set('agreed', { ...f.agreed, [k]: v })} />
  const usable = p.evidence.filter(e => !e.old)
  return (
    <Page title={p.guest.name} lead={p.guest.who} side={<span className="save-note" role="status">{note}</span>}>
      <Loading error={error} has /><Problem>{act.error || unsaved || bad}</Problem>
      <Now sentence={p.status_text} need={p.needs} then={p.next} />{p.blocked && p.status !== 'waiting' && <p className="note-box is-watch">{p.blocked}</p>}
      <div className="two"><div className="stack-20">
        <Panel title="1. The email you send"><div className="form"><Field label="Contact person"><input type="text" value={f.contact} onChange={e => set('contact', e.target.value)} /></Field><Field label="Official email address"><input type="email" value={f.email} onChange={e => set('email', e.target.value)} /></Field></div>
          <div className="pad">{!p.email_ready ? <p className="muted">{p.email_why_not}</p> : mail ? <div className="mail"><p><strong>To</strong> {mail.to} <Copy text={mail.to} name="address" /></p><p><strong>Subject</strong> {mail.subject} <Copy text={mail.subject} name="subject" /></p><pre>{mail.body}</pre><Copy text={mail.body} name="email" /></div>
            : <button className="btn" onClick={() => void save().then(() => get<typeof mail>(`${url}/email`)).then(m => { setMail(m); setBad('') }, e => setBad((e as Error).message))}>Show the email</button>}
            {p.email_ready && p.status === 'not_asked' && <button className="btn btn-teal" disabled={act.busy} onClick={() => void act.run(`${url}/asked`, {}, 'Now it waits for the reply.')}>I sent it</button>}</div></Panel>
        <Panel title="2. The reply"><div className="pad"><p className="muted">Save the reply as a file: the email itself, a PDF or a picture.</p>
          <Field label="Who sent it?" help="Not needed for an email file."><input type="email" value={sender} onChange={e => setSender(e.target.value)} /></Field><Upload path={`${url}/upload`} label="Upload the reply" accept=".eml,.pdf,.png,.jpg,.jpeg" extra={{ sender }} /></div>
          {p.evidence.length > 0 && <ul className="plain simple-list">{p.evidence.map(e => <li key={e.id}><div><strong>{e.name}</strong><p className={e.matches ? 'muted' : 'problem-text'}>{e.old ? 'From before the last change. It does not count any more.' : e.matches ? `From ${e.sender}` : `From ${e.sender || 'an unknown address'}: this is not the official address.`}</p>{read?.id === e.id && <pre>{read.text}</pre>}</div>
            {e.type === 'eml' ? <button className="btn btn-small" onClick={() => void get<{ text: string }>(`${url}/evidence/${e.id}/text`).then(r => setRead({ id: e.id, text: r.text }), x => setBad((x as Error).message))}>Read</button> : <a className="btn btn-small" href={e.url} target="_blank" rel="noreferrer">Open</a>}</li>)}</ul>}</Panel>
        <Panel title="3. What the guest agreed to"><div className="pad"><div className="ticks">{agree('face', 'Face')}{agree('voice', 'Voice')}{agree('script', 'This script')}{agree('rereleases', 'Posting it again later')}</div>
          <p className="field-name">Where</p><div className="ticks">{PLACES.map(([k, n]) => <Tick key={k} label={n} on={f.agreed.platforms.includes(k)} onChange={v => set('agreed', { ...f.agreed, platforms: v ? [...f.agreed.platforms, k] : f.agreed.platforms.filter(x => x !== k) })} />)}</div>
          <div className="form is-flat"><Field label="Valid until"><input type="date" value={f.valid_until === 'none' ? '' : f.valid_until} disabled={f.valid_until === 'none'} onChange={e => set('valid_until', e.target.value)} /></Field><Tick label="No end date" on={f.valid_until === 'none'} onChange={v => set('valid_until', v ? 'none' : '')} /></div>
          {p.status === 'waiting' && usable.length > 0 && <><Tick label="I read the reply. It is a clear yes, not only interest." on={clear} onChange={setClear} /><button className="btn btn-teal" disabled={!clear || act.busy} onClick={() => void save().then(ok => ok && act.run(`${url}/approve`, { evidence_id: usable[usable.length - 1]!.id, clear_yes: true }, 'The permission is approved.'))}>Mark as approved</button></>}</div></Panel>
        {p.last_look.ask && <Panel title="4. The guest's last look"><div className="pad"><p>Show the finished film to the guest. What did they say?</p><Field label="Their words" wide><textarea rows={2} value={words} onChange={e => setWords(e.target.value)} /></Field><div className="btns"><button className="btn btn-teal" disabled={act.busy} onClick={() => void act.run(`${url}/last_look`, { version_id: p.last_look.version_id, answer: 'yes', words })}>They said yes</button><button className="btn" disabled={act.busy || !words.trim()} onClick={() => void act.run(`${url}/last_look`, { version_id: p.last_look.version_id, answer: 'changes', words })}>They want changes</button></div></div></Panel>}
      </div><aside className="stack-20"><Panel title="Way of the permission"><Path steps={p.steps} /></Panel>
        {p.status !== 'rejected' && <Panel title="If the guest says no"><div className="pad">{p.status === 'approved' ? <Sure label="Permission is taken back" question="Stop everything with this guest now? Files are kept but leave the release folder." yes="Stop everything" onYes={() => void act.run(`${url}/withdraw`, { words: 'taken back' })} /> : <Sure label="The guest said no" question="Mark it as a no? The script is kept, and the work with this guest stops." yes="They said no" onYes={() => void act.run(`${url}/reject`, { words: 'said no' })} />}</div></Panel>}
        <Fold title="Everything that happened" note={String(p.history.length)}><ul className="plain">{p.history.map(h => <li key={h.id}>{h.what} <span className="muted">{when(h.at)}</span></li>)}</ul></Fold></aside></div>
    </Page>
  )
}
