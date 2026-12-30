import type { CSSProperties } from 'react'
import type { NoteFigureData } from '../../lib/types'

type Day = 'was' | 'new' | 'none'
const WEEK = ['M', 'T', 'W', 'T', 'F', 'S', 'S']
const onDays = (n: number) => `${n} ${n === 1 ? 'day' : 'days'}`
const on = (days: number[]) => days.filter(Boolean).length
/** `n` of the places, spread over the week: which days it will be is open. */
const spread = (places: number[], n: number) => new Set(Array.from({ length: Math.min(n, places.length) }, (_, i) => places[Math.floor((i * places.length) / n)]))

function Glass({ day }: { day: Day }) {
  if (day === 'none') return <i data-day="none" className="no-glass" />
  return <svg data-day={day} className={`glass ${day}`} viewBox="0 0 20 24"><path className="in" d="M3.6 7h12.8l-1.5 14.2H5.1z" /><path className="out" d="M2.5 2h15l-2.1 20H4.6z" /></svg>
}
const Dot = ({ day }: { day: Day }) => <i data-day={day} className={`dot ${day}`} />

/** The week behind the main step, and next week with the step taken. */
export function NoteFigure({ figure }: { figure: NoteFigureData }) {
  const style = { '--c': `var(--${figure.family})` } as CSSProperties
  if (figure.kind === 'meals') {
    const most = Math.max(1, ...figure.rows.map(({ value }) => Number(value)))
    return <figure className="advice-figure note-meals" style={style} aria-label={`${figure.what}, a day`}>
      <figcaption>{figure.what}, a day</figcaption>
      <ul>{figure.rows.map(({ label, value }) => {
        const grows = label === figure.grows
        return <li key={label}>
          <span>{label}{grows && ' '}{grows && <small>the step goes here</small>}</span>
          <span className={grows ? 'bar grows' : 'bar'} aria-hidden="true"><i style={{ width: `${(Number(value) / most) * 80}%` }} /></span>
          {' '}<b>{value} {figure.unit}</b>
        </li>
      })}</ul>
    </figure>
  }
  const { what, instead, rows, next } = figure
  const Mark = figure.kind === 'drink' ? Glass : Dot
  const drawn: { label: string; days: Day[] }[] = rows.map(({ label, days }) => ({ label, days: days.map((x) => (x ? 'was' : 'none')) }))
  let step = ''
  if (next) {
    const now = rows.find(({ label }) => label === (next.row ?? label))!.days
    const places = now.flatMap((x, n) => (Boolean(x) === Boolean(next.row) ? [n] : []))
    const taken = spread(places, next.row ? next.days : next.days - on(now))
    drawn.push({ label: next.label, days: now.map((x, n) => (taken.has(n) ? 'new' : x ? 'was' : 'none')) })
    step = !next.row ? `on any ${onDays(next.days)}` : next.days >= places.length ? `${instead}, every time` : `${instead}, on any ${onDays(next.days)}`
  }
  const read = `${what}: ${rows.map(({ label, days }) => `${label} on ${onDays(on(days))}`).join(', ')}.${next ? ` ${next.label}: ${step}.` : ''}`
  return <figure className="note-days" style={style} aria-label={read}>
    <div aria-hidden="true">
      <p><span />{WEEK.map((d, n) => <span key={n}>{d}</span>)}</p>
      {drawn.map(({ label, days }) => <p key={label} data-row={label}><span>{label}</span>{days.map((day, n) => <Mark key={n} day={day} />)}</p>)}
    </div>
    <figcaption><span><Mark day="was" /> {what}</span>{next && <span><Mark day="new" /> <span>{next.row ? step : 'to add, on any day'}</span></span>}</figcaption>
  </figure>
}
