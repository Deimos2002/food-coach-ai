import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { IsoDay, PlateView } from '../../lib/types'
import { PlateKey, SmallPlate } from '../day/Plate'
import type { useWeekDays } from '../day/useWeekDays'
import './WeekPlates.css'

/** "Rice, Lentil and 4 small foods" */
function foodsOf({ slices }: PlateView): string {
  const names = slices.flatMap((s) => s.name ?? [])
  const small = slices.reduce((n, s) => n + (s.name === null ? s.foods : 0), 0)
  return [names.join(', '), small > 0 && `${small} small ${small === 1 ? 'food' : 'foods'}`].filter(Boolean).join(' and ') || 'nothing on the plate'
}

/** The seven days on the table; tap one for its foods. */
export function WeekPlates({ days }: { days: ReturnType<typeof useWeekDays> }) {
  const [open, setOpen] = useState<IsoDay | null>(null)
  const name = (day: IsoDay) => new Date(`${day}T12:00:00`).toLocaleDateString('en-GB', { weekday: 'long' })
  const shown = days.find((x) => x.day === open)
  return <section className="week-plates" aria-label="What you ate, by weight">
    <h2>What you ate, by weight</h2>
    <div className="table-cloth"><div className="seven-plates">
      {days.map(({ day, future, view }) => <button key={day} type="button" aria-expanded={open === day} aria-label={`${name(day)} ${Number(day.slice(8))}`} disabled={future} onClick={() => setOpen(open === day ? null : day)}>
        <SmallPlate plate={view?.plate} /><span>{name(day).slice(0, 3)}</span>
      </button>)}
    </div></div>
    <p className="week-plates-note">{shown?.view
      ? <><b>{name(shown.day)}:</b> {foodsOf(shown.view.plate)}. <Link to={`/day/${shown.day}`}>Open {name(shown.day)}</Link></>
      : <span className="soft">Tap a day to see its foods.</span>}</p>
    <PlateKey />
  </section>
}
