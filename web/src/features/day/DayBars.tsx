import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { localDay } from '../../lib/dates'
import { formatDec } from '../../lib/format'
import type { IsoDay } from '../../lib/types'
import type { DayBar } from './daySeries'
import './DayBars.css'

const name = (day: IsoDay, options: Intl.DateTimeFormatOptions) => new Date(`${day}T12:00:00`).toLocaleDateString('en-GB', options)

function describe(bar: DayBar) {
  const { day, text, target, settled, logged } = bar
  const date = name(day, { weekday: 'short', day: 'numeric', month: 'short' })
  if (!logged) return bar.day > localDay() ? date : `${date}: not logged`
  return `${date}: ${text}${target === null ? '' : ` of ${formatDec(String(target), 0)}`} kcal${settled ? '' : ', not final'}`
}

/** Energy per day. Each day carries its own target mark, because targets follow body weight. */
export function DayBars({ bars, current }: { bars: DayBar[]; current?: IsoDay }) {
  const top = Math.max(1, ...bars.flatMap((bar) => [bar.value ?? 0, bar.target ?? 0])) * 1.06
  const dense = bars.length > 8
  return <div className={`bars${dense ? ' bars--dense' : ''}`}>
    <div className="bars-plot" role="group" aria-label="Energy per day">
      {bars.map((bar, i) => {
        const height = (bar.value ?? 0) / top
        return <Link key={bar.day} to={bar.day === localDay() ? '/' : `/day/${bar.day}`} aria-label={describe(bar)}
          aria-current={bar.day === current ? 'date' : undefined}
          className={`bar${bar.settled ? '' : ' bar--open'}${height < .16 ? ' bar--short' : ''}`}
          style={{ '--h': height, '--t': (bar.target ?? 0) / top, '--i': i } as CSSProperties}>
          <span className="bar-plot">
            <i />
            <b>{bar.day > localDay() && !bar.logged ? '' : (bar.label ?? bar.text)}</b>
            {bar.target !== null && <u />}
          </span>
          <span className="bar-day">{bar.day === localDay() && !dense ? 'Today' : name(bar.day, dense ? { day: 'numeric' } : { weekday: 'short' })}</span>
        </Link>
      })}
    </div>
    <p className="bars-key">
      <span className="bars-key-target">Daily target</span>
      {bars.some((bar) => bar.logged && !bar.settled) && <span className="bars-key-open">Day still open, or a food without an exact value</span>}
    </p>
  </div>
}
