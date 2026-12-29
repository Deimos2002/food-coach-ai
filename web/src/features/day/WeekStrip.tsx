import { isoWeekOf } from '../../lib/dates'
import type { IsoDay } from '../../lib/types'
import { SmallPlate } from './Plate'
import { useWeekDays } from './useWeekDays'

/** The week of the day in view as seven small plates; tap one to open that day. */
export function WeekStrip({ day, onPick }: { day: IsoDay; onPick: (day: IsoDay) => void }) {
  return <nav className="week-strip" aria-label="Days of the week">
    {useWeekDays(isoWeekOf(day)).map(({ day: d, future, view }) => {
      const date = new Date(`${d}T12:00:00`)
      const label = date.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' }).replace(',', '')
      return <button key={d} type="button" aria-label={label} aria-current={d === day ? 'date' : undefined} disabled={future} onClick={() => onPick(d)}>
        <SmallPlate plate={view?.plate} />
        <span>{label[0]} {date.getDate()}</span>
      </button>
    })}
  </nav>
}
