import { useEffect, useRef, useState } from 'react'
import { isNews } from './format'
import { usePoll, useNote, useRoute } from './hooks'
import { Icon } from './icons'
import type { Home } from './types'
import { Calendar } from './screens/Calendar'
import { CrewScreen } from './screens/Crew'
import { FilmScreen } from './screens/Film'
import { LibraryScreen } from './screens/Library'
import { NewsDesk } from './screens/NewsDesk'
import { SettingsScreen } from './screens/Settings'
import { ShowsScreen } from './screens/Shows'
import { Tonight } from './screens/Tonight'

const NAV = [
  ['tonight', 'Tonight', Icon.tonight], ['calendar', 'Calendar', Icon.calendar], ['news', 'News Desk', Icon.news], ['library', 'Library', Icon.library],
  ['shows', 'Shows', Icon.shows], ['crew', 'Crew', Icon.crew], ['settings', 'Settings', Icon.settings],
] as const

export function App() {
  const [screen = 'tonight', id] = useRoute()
  const home = usePoll<Home>('/home')
  const note = useNote()
  const [more, setMore] = useState(false)
  const waiting = home.data?.waiting.filter(i => !isNews(i)).length ?? 0
  const newsWaiting = home.data?.waiting.filter(isNews).length ?? 0
  useEffect(() => { setMore(false); window.scrollTo(0, 0) }, [screen, id])
  const first = useRef(true)
  useEffect(() => {                                           // a new screen: a screen reader starts at its content
    if (first.current) first.current = false
    else document.getElementById('main')?.focus({ preventScroll: true })
  }, [screen, id])
  useEffect(() => { document.title = waiting ? `(${waiting}) LUXE Video OS` : 'LUXE Video OS' }, [waiting])
  const here = screen === 'film' ? 'tonight' : screen

  return (
    <div className={`app ${screen === 'film' ? 'in-film' : ''}`}>
      <a className="skip" href="#main" onClick={e => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to the content</a>
      <nav className="nav" aria-label="Screens">
        <a className="logo" href="#/tonight"><img src="/wordmark.svg" alt="LUXE Studios" width="134" height="60" /></a>
        <ul className={more ? 'show-more' : ''}>
          {NAV.map(([to, label, I], n) => (
            <li key={to} className={n > 3 ? 'extra' : ''}>
              <a href={`#/${to}`} aria-current={here === to ? 'page' : undefined}><I /><span>{label}</span>
                {(to === 'tonight' ? waiting : to === 'news' ? newsWaiting : 0) > 0 && <b className="badge">{to === 'news' ? newsWaiting : waiting}<span className="sr"> need you</span></b>}</a>
            </li>
          ))}
          <li className="more"><button aria-expanded={more} onClick={() => setMore(!more)} className={NAV.slice(4).some(n => n[0] === here) ? 'is-here' : ''}><Icon.more /><span>More</span></button></li>
        </ul>
      </nav>
      <main id="main" tabIndex={-1}>
        {screen === 'film' && id ? <FilmScreen key={id} id={id} />
          : screen === 'calendar' ? <Calendar />
          : screen === 'shows' ? <ShowsScreen />
          : screen === 'library' ? <LibraryScreen />
          : screen === 'news' ? <NewsDesk />
          : screen === 'crew' ? <CrewScreen />
          : screen === 'settings' ? <SettingsScreen />
          : <Tonight home={home} />}
      </main>
      <div className="note" role="status">{note && <p key={note.id}>{note.text}</p>}</div>
    </div>
  )
}
