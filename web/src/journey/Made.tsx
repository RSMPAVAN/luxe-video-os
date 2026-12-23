import { fileUrl } from '../api'
import { mmss, toDate, when, words } from '../format'
import { ScriptReader } from '../review/Script'
import type { Film, Loop, Made, MadeFile, Stage } from '../types'

const Link = ({ href, children }: { href: string; children: string }) => (/^https?:/i.test(href) ? <a href={href} target="_blank" rel="noreferrer">{children}<span className="sr"> (opens a new window)</span></a> : <span>{children}</span>)
export const stamp = (t: number) => { const s = when(t); return / /.test(s.replace(/\u00a0/g, '')) ? s : `${s} today` }

/** "1) this 2) that" or "1. this 2. that" is easier to read as a list. */
export function Careful({ text }: { text: string }) {
  const parts = /^\s*1[).]\s/.test(text) ? text.split(/(?:^|\s)\d+[).]\s+/).filter(Boolean) : []
  return <div className="careful careful-big"><strong>Read carefully.</strong> {parts.length > 1 ? <ul>{parts.map(p => <li key={p}>{p}</li>)}</ul> : text}</div>
}

function File({ f }: { f: MadeFile }) {
  const name = f.shot !== undefined ? `Shot ${f.shot}` : f.line !== undefined ? `Line ${f.line}` : f.name !== undefined ? String(f.name) : f.label === 'clean' ? 'Without the studio mark' : f.label ? words(f.label) : f.kind === 'image' ? 'Picture' : f.kind === 'sound' ? 'Sound' : 'Film'
  const time = f.t0 !== undefined && f.t1 !== undefined ? `${mmss(f.t0)} to ${mmss(f.t1)}` : f.seconds !== undefined ? `${Math.round(f.seconds)} seconds` : ''
  return (
    <li className={`file file-${f.kind}`}>
      {f.kind === 'image' && <a href={fileUrl(f.path)} target="_blank" rel="noreferrer"><img src={fileUrl(f.path)} alt={`Open ${name}`} loading="lazy" /></a>}
      {f.kind === 'video' && <video src={fileUrl(f.path) + '#t=0.1'} controls playsInline preload="metadata" aria-label={name} />}
      <div><p><strong>{f.text?.speaker || name}</strong>{f.text?.speaker ? <span className="muted">, {name.toLowerCase()}</span> : ''}{time && <span className="muted">, {time}</span>}</p>
        {f.text && <p lang="te-Latn">{f.text.te}</p>}{f.text && <p className="muted">{f.text.en}</p>}{f.note && <p className="muted">{f.note}</p>}</div>
      {f.kind === 'sound' && <audio src={fileUrl(f.path)} controls preload="none" aria-label={`${name}${f.text ? ': ' + f.text.en : ''}`} />}
    </li>
  )
}
const Files = ({ files }: { files: MadeFile[] }) => <ul className={`plain files${files.every(f => f.kind === 'sound') ? ' files-sound' : ''}`}>{files.map((f, i) => <File key={i + f.path} f={f} />)}</ul>

/** The owner sent it back: his words, shown where the work went back to. */
export const CameBack = ({ loops }: { loops: Loop[] }) => (
  <>{loops.map(l => (
    <div key={l.at} className="back-box">
      <h3>You sent it back here</h3>
      <p className="muted">{stamp(l.at)}{l.version ? `, after version ${l.version}` : ''}</p>
      <ul>{l.comments.map((c, i) => <li key={i}>{c.t !== null && `At ${mmss(c.t)}: `}“{c.text}”{c.change_made && <span className="muted"> {c.change_made}</span>}</li>)}</ul>
    </div>))}</>
)

export function Decisions({ stage, loops, names }: { stage: Stage; loops: Loop[]; names: (id: string | null) => string }) {
  if (!stage.decisions.length) return null
  return (
    <ol className="plain rows">
      {stage.decisions.map((d, i) => {
        const loop = d.decision === 'rework' ? loops.find(l => l.at === d.at) : undefined
        return (
          <li key={i}>
            <p><strong>{d.by === 'checks' ? 'Checked automatically' : d.decision === 'approve' ? 'You approved' : d.decision === 'reject' ? 'You rejected' : 'You sent back'}{d.by === 'owner' && d.version ? ` version ${d.version}` : ''}</strong>, {stamp(d.at)}</p>
            {d.by === 'checks' && <p className="muted">News does not wait for you. It passed the news checks.</p>}
            {loop?.to && <p>It went back to {names(loop.to)}.</p>}
            {loop && loop.comments.length > 0 && <ul>{loop.comments.map((c, k) => <li key={k}>{c.t !== null && `At ${mmss(c.t)}: `}“{c.text}”</li>)}</ul>}
          </li>
        )
      })}
    </ol>
  )
}

export const CheckList = ({ checks }: { checks: NonNullable<Made['checks']> }) => (
  <ul className="plain rows">{checks.map(c => <li key={c.check} className="pair"><span>{words(c.check)}</span><span className={c.ok ? 'muted' : 'problem-text'}>{c.ok ? 'Passed' : 'Failed'}{c.value !== null && c.value !== '' ? `, ${c.value}` : ''}</span></li>)}</ul>
)

const SURE: Record<string, string> = { certain: 'Certain', likely: 'Likely', debated: 'Experts disagree' }

/** What a stage really made. Each part shows only if it exists. */
export function MadeView({ stage, film }: { stage: Stage; film: Film }) {
  const m = stage.made
  const script = stage.id === 'script' || stage.id === 'written' ? film.script : null
  const date = m.plan && toDate(m.plan.date)
  return (
    <>
      {m.plan && <dl className="facts">
        <dt>Topic</dt><dd>{m.plan.topic || 'Open, the crew chooses'}</dd><dt>Show</dt><dd>{m.plan.show}</dd>
        {date && <><dt>Planned for</dt><dd>{when(m.plan.date)}</dd></>}
        <dt>Languages</dt><dd>{m.plan.languages.replaceAll('+', ' and ')}</dd><dt>Goes to</dt><dd>{m.plan.platforms.replaceAll('+', ', ')}</dd>
        {m.plan.notes && <><dt>Your notes</dt><dd>{m.plan.notes}</dd></>}
      </dl>}
      {m.reports && <ul className="plain rows">{m.reports.map((r, i) => <li key={i}><p><strong>{r.outlet}</strong>{r.official && ', official source'}{r.at && <span className="muted">, {when(r.at)}</span>}</p><p><Link href={r.link}>{r.title}</Link></p></li>)}</ul>}
      {m.claims && <><h3>What the reports agree on</h3><ol className="numbered">{m.claims.map(c => <li key={c.number} value={c.number}><p>{c.claim}</p><p className="links">{c.links.map((l, i) => <Link key={i} href={l.link}>{l.outlet}</Link>)}</p></li>)}</ol></>}
      {m.facts && <>
        <h3>{m.facts.length} facts, each with its source</h3>
        <ol className="numbered">{m.facts.map(f => <li key={f.number} value={f.number}><p>{f.claim}</p><p className="links">{f.link || f.title ? <Link href={f.link}>{f.title || 'Open the source'}</Link> : <span className="muted">No source page was saved</span>}{f.confidence && <span className="muted">{SURE[f.confidence] ?? words(f.confidence)}</span>}</p></li>)}</ol>
        {m.careful && <><h3>What to be careful with</h3><p>{m.careful}</p></>}
      </>}
      {m.ideas && <>
        {m.ideas.map((o, i) => ({ o, n: i + 1 })).sort((a, b) => Number(b.o.picked) - Number(a.o.picked)).map(({ o, n }) => (
          <article key={n} className={`idea ${o.picked ? 'is-picked' : ''}`}>
            <h3>Idea {n}{o.picked ? ', picked' : ', not picked'}</h3>
            <p className="idea-hook">{o.hook}</p>
            {o.picked ? <><p>{o.story}</p>{m.why && <><h4>Why this one</h4><p>{m.why}</p></>}</> : null}
            <details><summary>{o.picked ? 'Why people keep watching, and the risk' : 'Read this idea'}</summary>
              {!o.picked && <p>{o.story}</p>}{o.why_it_holds && <p><b>Why people keep watching:</b> {o.why_it_holds}</p>}{o.risk && <p><b>Risk:</b> {o.risk}</p>}</details>
          </article>))}
      </>}
      {m.words && <div lang="te" className="news-words"><h3>{m.words.headline}</h3>{m.words.headline_en && <p lang="en" className="muted">{m.words.headline_en}</p>}<ul>{m.words.facts.map(x => <li key={x}>{x}</li>)}</ul>{m.words.caption && <p>{m.words.caption}</p>}</div>}
      {m.sent_back?.map((s, i) => <div key={i} className="back-box"><h3>{s.by} sent it back</h3>{s.at && <p className="muted">{stamp(s.at)}</p>}<ul>{s.problems.map(p => <li key={p}>{p}</li>)}</ul></div>)}
      {script && <ScriptReader version={script} />}
      {m.changed && <><h3>What the checker changed</h3><ul>{m.changed.map(c => <li key={c}>{c}</li>)}</ul></>}
      {m.versions && m.versions.length > 1 && <><h3>Versions</h3><ul className="plain rows">{[...m.versions].reverse().map(v => <li key={v.id}><p><strong>Version {v.number}</strong><span className="muted">, {stamp(v.made_at)}</span></p>{v.change_plan && <p>{v.change_plan}</p>}</li>)}</ul></>}
      {m.files && <Files files={m.files} />}
      {m.checks && <><h3>{m.checks.every(c => c.ok) ? `All ${m.checks.length} checks passed` : `${m.checks.filter(c => !c.ok).length} of ${m.checks.length} checks failed`}</h3><CheckList checks={m.checks} /></>}
      {m.score && <><h3>Score from the {stage.steps.find(s => s.name === 'score')?.agent || 'crew'}</h3><dl className="facts">{Object.entries(m.score).flatMap(([k, v]) => [<dt key={k}>{words(k)}</dt>, <dd key={k + 'v'}>{typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd>])}</dl></>}
      {m.other?.map(o => <section key={o.name}><h3>{words(o.name)}</h3>{o.files.length > 0 && <Files files={o.files} />}{o.text.length > 0 && <ul>{o.text.map(t => <li key={t}>{t}</li>)}</ul>}{!o.files.length && !o.text.length && <p className="muted">This step finished. It saved nothing that can be shown.</p>}</section>)}
    </>
  )
}
