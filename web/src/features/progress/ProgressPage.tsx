import { useState } from 'react'
import { useQueries } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ApiError, getWeek } from '../../lib/api'
import { addDays, isoWeekOf, localDay, weekLabel } from '../../lib/dates'
import { formatDec, nutrientDisplayValue, progressAverage } from '../../lib/format'
import { Button, PageHeader } from '../../ui'
import { DayBars } from '../day/DayBars'
import { useDaySeries } from '../day/daySeries'
import { WeightPanel } from '../weight/WeightPage'
import './ProgressPage.css'

export function ProgressPage({ today = localDay() }: { today?: string } = {}) {
  const [period, setPeriod] = useState<'week' | 'month'>('week')
  const [anchor, setAnchor] = useState(today)
  const date = new Date(`${anchor}T12:00:00`)
  const start = period === 'week' ? addDays(anchor, -((date.getDay() + 6) % 7)) : localDay(new Date(date.getFullYear(), date.getMonth(), 1))
  const count = period === 'week' ? 7 : new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate()
  const days = Array.from({ length: count }, (_, i) => addDays(start, i))
  const weeks = [...new Set(days.map(isoWeekOf))]
  const weekQueries = useQueries({ queries: weeks.map(week => ({ queryKey: ['week', week], queryFn: () => getWeek(week) })) })
  const { views: dayQueries, targets, bars } = useDaySeries(days)
  const calories = dayQueries.map(query => query.data?.status === 'complete' ? nutrientDisplayValue(query.data.nutrients.energy_kcal) : null)
  const knownCalories = calories.filter(value => value !== null)
  const protein = dayQueries.map((query, i) => query.data?.status === 'complete' && targets[i]?.data ? nutrientDisplayValue(query.data.nutrients.protein) : null)
  const known = protein.filter(value => value !== null).length
  const hits = protein.filter((value, i) => value !== null && value >= (targets[i]?.data?.protein_g ?? Infinity)).length
  const errors = [...weekQueries, ...dayQueries, ...targets].filter(query => query.error && !(query.error instanceof ApiError && query.error.status === 404))
  const loading = [...weekQueries, ...dayQueries, ...targets].some(query => query.isPending)
  function move(n: number) {
    setAnchor(period === 'week' ? addDays(anchor, n * 7) : localDay(new Date(date.getFullYear(), date.getMonth() + n, 1)))
  }
  return <div className="split">
    <main className="lead">
      <PageHeader title="Progress" actions={<div className="progress-controls">
        <div role="group" aria-label="Period">
          <Button variant={period === 'week' ? 'primary' : 'secondary'} aria-pressed={period === 'week'} onClick={() => setPeriod('week')}>Week</Button>
          <Button variant={period === 'month' ? 'primary' : 'secondary'} aria-pressed={period === 'month'} onClick={() => setPeriod('month')}>Month</Button>
        </div>
        <nav aria-label="Progress dates">
          <Button variant="ghost" aria-label={`Previous ${period}`} onClick={() => move(-1)}>‹</Button>
          <span>{period === 'week' ? weekLabel(isoWeekOf(anchor)) : date.toLocaleDateString('en', { month: 'long', year: 'numeric' })}</span>
          <Button variant="ghost" aria-label={`Next ${period}`} onClick={() => move(1)}>›</Button>
        </nav>
      </div>} />
      {loading && <p role="status" className="visually-hidden">Loading progress...</p>}
      {errors.map((query, i) => <p role="alert" key={i}>{query.error?.message}</p>)}
      <p className="reading">
        <strong key={`${start}${knownCalories.length}`}>{formatDec(progressAverage(knownCalories), 0)}</strong>
        <span>{knownCalories.length ? `kcal a day, average of the ${knownCalories.length} complete ${knownCalories.length === 1 ? 'day' : 'days'} with exact values` : 'No complete day with exact values yet'}</span>
      </p>
      <DayBars bars={bars} current={today} />
      {targets.some(query => query.error instanceof ApiError && query.error.status === 404) && <Link className="progress-link" to="/profile">Set your targets</Link>}
      <section className="progress-protein"><h2>Protein</h2><p>{hits} of {known} known days hit target; {days.length - known} unknown</p></section>
      <details className="progress-details">
        <summary>Targets for each day</summary>
        <dl className="progress-targets">{days.map((day, i) => <div key={day}><dt><time dateTime={day}>{day}</time></dt><dd>{targets[i]?.data?.kcal ?? '?'} kcal</dd></div>)}</dl>
      </details>
    </main>
    <aside className="side"><WeightPanel /></aside>
  </div>
}
