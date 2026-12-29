import type { ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import './AppShell.css'
import { ThemeToggle } from './ThemeToggle'

const icons = {
  Today: 'M4 5h16v15H4z M8 3v4 M16 3v4 M4 10h16',
  Week: 'M4 6h16 M4 12h10 M4 18h13',
  Trends: 'M4 17l5-5 4 3 7-8',
  Me: 'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M4 21a8 8 0 0 1 16 0',
}

function NavIcon({ name }: { name: keyof typeof icons }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24"><path d={icons[name]} /></svg>
}

/** `bar`: what stays on screen on every tab. */
export function AppShell({ bar, children }: { bar?: ReactNode; children: ReactNode }) {
  const { pathname } = useLocation()
  const section = pathname.split('/')[1] ?? ''
  const todayActive = section === '' || section === 'day' || section === 'add'
  return (
    <div className="app-shell">
      <header className="app-topbar">
        <Link className="app-brand" to="/">Foodcoach</Link>
        <nav className="app-shell-nav" aria-label="Primary">
          <Link to="/" aria-current={todayActive ? 'page' : undefined}><NavIcon name="Today" />Today</Link>
          <NavLink to="/week"><NavIcon name="Week" />Week</NavLink>
          <NavLink to="/trends"><NavIcon name="Trends" />Trends</NavLink>
          <NavLink to="/me"><NavIcon name="Me" />Me</NavLink>
        </nav>
        {bar}
        <ThemeToggle />
      </header>
      {/* Keyed by section so a page fades in, but moving between days keeps the chart mounted. */}
      <div className="app-content" key={section === '' ? 'day' : section}>{children}</div>
    </div>
  )
}
