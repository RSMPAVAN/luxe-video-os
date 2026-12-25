import { useEffect, useRef, useState } from 'react'
import { isNews } from './format'
import { usePoll, useNote, useRoute } from './hooks'
import { Icon } from './icons'
import type { Home } from './types'
import { Calendar } from './screens/Calendar'
import { CrewScreen } from './screens/Crew'
import { FilmScreen } from './screens/Film'
import { LibraryScreen } from './screens/Library'
import { NewsDesk } from './wings/news'
import { Production } from './screens/Production'
import { SettingsScreen } from './screens/Settings'
import { Tonight } from './screens/Tonight'
import { Approvals } from './wings/approvals'
import { BrandRequest, StoryBuilder } from './wings/brand'
import { Characters } from './wings/characters'
import { Encounter, Permission } from './wings/encounter'
import { AddReview, Movies } from './wings/movies'
import { PostPack } from './wings/postpack'
import { Releases } from './wings/releases'
import { RequestDetails } from './wings/requests'
import { ControlRoom } from './wings/system'
import { Ideas } from './wings/ideas'
import { ShowsRoom } from './wings/shows'

type Entry = readonly [string, string, () => React.ReactNode]
const NAV: readonly (readonly [string, readonly Entry[]])[] = [
  ['Work', [['tonight', 'Today', Icon.tonight], ['approvals', 'Approvals', Icon.approvals], ['production', 'Production', Icon.production], ['calendar', 'Schedule', Icon.calendar]]],
  ['Shows', [['news', 'News Desk', Icon.news], ['shows', 'Daily shows', Icon.shows], ['movies', 'Movies', Icon.movies], ['encounter', 'The Encounter', Icon.encounter], ['brand', 'Brand studio', Icon.brand]]],
  ['Studio', [['system', 'Control room', Icon.system], ['characters', 'Characters', Icon.characters], ['settings', 'Settings', Icon.settings]]],
]
// Pages that open from another page. The menu keeps the page they belong to marked.
const PARENT: Record<string, string> = { film: 'production', request: 'production', pack: 'production', releases: 'calendar', review: 'movies', permission: 'encounter', story: 'brand', library: 'characters', crew: 'system' }

export function App() {
  const [screen = 'tonight', id] = useRoute()
  const home = usePoll<Home>('/home')
  const note = useNote()
  const [more, setMore] = useState(false)
  const other = usePoll<{ other: unknown[] }>('/approvals', 15_000).data?.other?.length ?? 0      // guests, sheets, ideas: all that needs his answer
  const waiting = (home.data?.waiting.filter(i => !isNews(i)).length ?? 0) + other
  const newsWaiting = home.data?.waiting.filter(isNews).length ?? 0
  useEffect(() => { setMore(false); window.scrollTo(0, 0) }, [screen, id])
  const first = useRef(true)
  useEffect(() => {                                           // a new screen: a screen reader starts at its content
    if (first.current) first.current = false
    else document.getElementById('main')?.focus({ preventScroll: true })
  }, [screen, id])
  useEffect(() => { document.title = waiting ? `(${waiting}) LUXE Video OS` : 'LUXE Video OS' }, [waiting])
  const here = PARENT[screen] ?? screen

  return (
    <div className={`app ${screen === 'film' ? 'in-film' : screen === 'tonight' ? 'in-home' : ''}`}>
      <a className="skip" href="#main" onClick={e => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to the content</a>
      <nav className="nav" aria-label="Screens">
        <a className="logo" href="#/tonight"><img src="/wordmark.svg" alt="LUXE Studios" width="98" height="44" /></a>
        <a className="btn btn-teal new-idea" href="#/ideas" aria-current={here === 'ideas' ? 'page' : undefined}>Add my idea</a>
        <div className={more ? 'groups show-more' : 'groups'}>
          {NAV.map(([group, entries], g) => <section key={group} aria-label={group}>
            <h2>{group}</h2>
            <ul>{entries.map(([to, label, I]) => {
              const n = to === 'approvals' ? waiting : to === 'news' ? newsWaiting : 0
              return <li key={to} className={g ? 'extra' : ''}><a href={`#/${to}`} aria-current={here === to ? 'page' : undefined}><I /><span>{label}</span>{n > 0 && <b className="badge">{n}<span className="sr"> need you</span></b>}</a></li>
            })}</ul>
          </section>)}
          <button className={`more ${NAV.slice(1).some(([, e]) => e.some(x => x[0] === here)) ? 'is-here' : ''}`} aria-expanded={more} onClick={() => setMore(!more)}><Icon.more /><span>More</span></button>
        </div>
      </nav>
      <main id="main" tabIndex={-1}>
        {screen === 'film' && id ? <FilmScreen key={id} id={id} />
          : screen === 'calendar' ? <Calendar />
          : screen === 'shows' ? <ShowsRoom key={id} id={id} />
          : screen === 'production' ? <Production home={home} />
          : screen === 'system' ? <ControlRoom id={id} />
          : screen === 'ideas' ? <Ideas key={id} id={id} />
          : screen === 'approvals' ? <Approvals />
          : screen === 'movies' ? <Movies key={id} id={id} />
          : screen === 'review' ? <AddReview key={id} id={id} />
          : screen === 'encounter' ? <Encounter key={id} id={id} />
          : screen === 'permission' ? <Permission key={id} id={id} />
          : screen === 'brand' ? <BrandRequest key={id} id={id} />
          : screen === 'story' ? <StoryBuilder key={id} id={id} />
          : screen === 'characters' ? <Characters />
          : screen === 'pack' ? <PostPack key={id} id={id} />
          : screen === 'releases' ? <Releases />
          : screen === 'request' ? <RequestDetails key={id} id={id} />
          : screen === 'library' ? <LibraryScreen />
          : screen === 'news' ? <NewsDesk id={id} />
          : screen === 'crew' ? <CrewScreen />
          : screen === 'settings' ? <SettingsScreen />
          : <Tonight home={home} />}
      </main>
      <div className="note" role="status">{note && <p key={note.id}>{note.text}</p>}</div>
    </div>
  )
}
