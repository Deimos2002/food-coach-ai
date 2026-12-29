import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getWeek } from '../../lib/api'
import { DayBars } from '../day/DayBars'
import { useDaySeries } from '../day/daySeries'
import { WeekReading } from './WeekReading'
import { addWeeks, daysOfWeek, isoWeekOf, localDay, weekLabel } from '../../lib/dates'
import { Button } from '../../ui/Button'
import { PageHeader } from '../../ui/PageHeader'
import { CoachCard } from './CoachCard'
import { FoodGuide } from './FoodGuide'
import { Swaps } from './Swaps'
import './CoachPage.css'

export function CoachPage() {
  const [isoWeek, setIsoWeek] = useState(() => isoWeekOf(localDay()))
  const query = useQuery({ queryKey: ['week', isoWeek], queryFn: () => getWeek(isoWeek), retry: false })
  const { bars } = useDaySeries(daysOfWeek(isoWeek))
  return <div className="split">
    <main className="lead">
      <PageHeader title="Coach" actions={<nav className="coach-week-nav" aria-label="Coach week">
        <Button variant="ghost" aria-label="Previous week" onClick={() => setIsoWeek(addWeeks(isoWeek, -1))}>‹</Button>
        <span aria-live="polite">{weekLabel(isoWeek)}</span>
        <Button variant="ghost" aria-label="Next week" onClick={() => setIsoWeek(addWeeks(isoWeek, 1))}>›</Button>
      </nav>} />
      {query.isPending && <p role="status">Loading week…</p>}
      {query.error && <div className="coach-error">
        <p role="alert">{query.error.message}</p>
        <Button variant="secondary" onClick={() => void query.refetch()}>Retry loading week</Button>
      </div>}
      {query.data && <WeekReading sheet={query.data.fact_sheet} completeDays={query.data.complete_days}><DayBars bars={bars} /></WeekReading>}
      {query.data?.guide && <FoodGuide guide={query.data.guide} past={isoWeek < isoWeekOf(localDay())} />}
    </main>
    <aside className="side">
      {query.data && <CoachCard isoWeek={isoWeek} completeDays={query.data.complete_days} />}
      {query.data && <Swaps key={isoWeek} isoWeek={isoWeek} week={query.data} />}
    </aside>
  </div>
}
