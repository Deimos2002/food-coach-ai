import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useLocation } from 'react-router-dom'
import { getWeek } from '../../lib/api'
import { addWeeks, isoWeekOf, localDay, weekLabel } from '../../lib/dates'
import { Button } from '../../ui/Button'
import { useWeekDays } from '../day/useWeekDays'
import { CoachCard } from './CoachCard'
import './CoachPage.css'
import { FoodGuide } from './FoodGuide'
import { Swaps } from './Swaps'
import { WeekFigures } from './WeekFigures'
import { WeekPlates } from './WeekPlates'
import { weekSentence } from './weekSentence'

export function CoachPage() {
  const thisWeek = isoWeekOf(localDay())
  const { isoWeek: asked } = (useLocation().state ?? {}) as { isoWeek?: string }
  const [isoWeek, setIsoWeek] = useState(asked ?? thisWeek)
  const query = useQuery({ queryKey: ['week', isoWeek], queryFn: () => getWeek(isoWeek), retry: false })
  const days = useWeekDays(isoWeek)
  const past = isoWeek < thisWeek
  const logged = days.some(({ view }) => view?.meals.some((meal) => meal.items.length > 0))
  const { data } = query
  return <div className="split week-page">
    <main className="lead">
      <header className="week-header"><nav aria-label="Week">
        <Button variant="ghost" aria-label="Previous week" onClick={() => setIsoWeek(addWeeks(isoWeek, -1))}>‹</Button>
        <span aria-live="polite">{weekLabel(isoWeek)}</span>
        <Button variant="ghost" aria-label="Next week" disabled={isoWeek >= thisWeek} onClick={() => setIsoWeek(addWeeks(isoWeek, 1))}>›</Button>
      </nav></header>
      {query.isPending && <p role="status">Loading week…</p>}
      {query.error && <div className="coach-error">
        <p role="alert">{query.error.message}</p>
        <Button variant="secondary" onClick={() => void query.refetch()}>Retry loading week</Button>
      </div>}
      {data && <>
        <h1 className="week-sentence">{!days.some((x) => x.loading) && weekSentence(data.guide.lines, { logged, past })}</h1>
        <FoodGuide guide={data.guide} past={past} />
      </>}
    </main>
    <aside className="side" aria-label="Coach">
      {data && <>
        <CoachCard isoWeek={isoWeek} completeDays={data.complete_days} onLastWeek={isoWeek === thisWeek ? () => setIsoWeek(addWeeks(isoWeek, -1)) : undefined} />
        <WeekFigures sheet={data.fact_sheet} />
        <Swaps key={isoWeek} isoWeek={isoWeek} week={data} />
      </>}
    </aside>
    {data && <WeekPlates key={`plates ${isoWeek}`} days={days} />}
  </div>
}
