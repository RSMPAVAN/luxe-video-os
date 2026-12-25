import type { ReactNode } from 'react'

const Svg = ({ children, size = 20 }: { children: ReactNode; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="square" strokeLinejoin="round" aria-hidden="true">{children}</svg>
)
// Square ends and straight cuts, like the letters of the logo.
export const Icon = {
  script: () => <Svg><path d="M6 3h9l4 4v14H6zM9 11h7M9 15h7" /></Svg>,
  film: () => <Svg><path d="M3 5h18v14H3zM10 9l5 3-5 3z" /></Svg>,
  system: () => <Svg><path d="M3 12h4l3-7 4 14 3-7h4" /></Svg>,
  production: () => <Svg><path d="M4 5h4v14H4zM10 5h4v9h-4zM16 5h4v6h-4z" /></Svg>,
  tonight: () => <Svg><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5Z" /></Svg>,
  calendar: () => <Svg><path d="M4 6h16v14H4zM4 11h16M8 3v4M16 3v4" /></Svg>,
  shows: () => <Svg><path d="M4 4h7v7H4zM13 13h7v7h-7zM13 4h7v7h-7zM4 13h7v7H4z" /></Svg>,
  library: () => <Svg><path d="M5 4v16M10 4v16M15 4l5 16" /></Svg>,
  news: () => <Svg><path d="M4 5h13v14H4zM17 9h3v10h-3M8 9h5M8 13h5" /></Svg>,
  crew: () => <Svg><circle cx="9" cy="8" r="4" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a4 4 0 0 1 0 7M18.5 14.5A6.5 6.5 0 0 1 21.5 20" /></Svg>,
  settings: () => <Svg><path d="M4 7h9M19 7h1M4 17h1M11 17h9" /><circle cx="16" cy="7" r="2.5" /><circle cx="8" cy="17" r="2.5" /></Svg>,
  approvals: () => <Svg><path d="M4 4h16v16H4zM8 12l3 3 5-6" /></Svg>,
  movies: () => <Svg><path d="M4 9h16v11H4zM4 9l1-5 15 1-1 4M9 4.5l-1 4M14 5l-1 4" /></Svg>,
  encounter: () => <Svg><path d="M9 4h6v9H9zM5 11v2a7 7 0 0 0 14 0v-2M12 20v1" /></Svg>,
  brand: () => <Svg><path d="M4 9h16v11H4zM8 9V6l4-3 4 3v3" /></Svg>,
  characters: () => <Svg><circle cx="12" cy="8" r="4" /><path d="M4 20a8 8 0 0 1 16 0" /></Svg>,
  releases: () => <Svg><path d="M5 12a7 7 0 0 1 12-5l2 2M19 4v5h-5M19 12a7 7 0 0 1-12 5l-2-2M5 20v-5h5" /></Svg>,
  more: () => <Svg><path d="M4 7h16M4 12h16M4 17h16" /></Svg>,
  back: () => <Svg><path d="M15 5l-7 7 7 7" /></Svg>,
  play: () => <Svg><path d="M7 5l11 7-11 7z" fill="currentColor" /></Svg>,
  pause: () => <Svg><path d="M8 5v14M16 5v14" strokeWidth="4" /></Svg>,
  sound: () => <Svg><path d="M4 10v4M8 7v10M12 4v16M16 8v8M20 10v4" /></Svg>,
  model: () => <Svg><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5" /></Svg>,
}
