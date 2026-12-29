import { useState, type ReactNode } from 'react'
import { localDay } from '../../lib/dates'
import { formatDec } from '../../lib/format'
import type { Family, GuideLine } from '../../lib/types'
import { SmallPlate } from '../day/Plate'
import './FoodGuide.css'

/** Name, colour, and what counts, per line of the guide. */
const ROWS: Record<string, [name: string, family: Family, counts: string]> = {
  fruit_veg: ['Fruit and veg', 'veg', 'Five 80 g portions a day. The dashed line is 400 g.'],
  pulses: ['Beans, lentils', 'seed', 'A serving counts from 40 g.'],
  fish: ['Fish', 'fish', 'A serving counts from 40 g. One of the two should be oily: salmon, sardines, mackerel, trout.'],
  wholegrain: ['Whole grains', 'seed', 'A day counts from 25 g.'],
  nuts: ['Unsalted nuts', 'seed', 'A small handful a day; a day counts from 10 g.'],
  processed_meat: ['Processed meat', 'limit', 'Ham, bacon, sausages, pâté.'],
  red_meat: ['Red meat', 'limit', 'Beef, veal, lamb and the like, without poultry.'],
  sugary_drinks: ['Sugary drinks', 'limit', 'One 200 ml glass a day at most. Fruit juice counts here.'],
}
/** The height of the fruit and veg bars, so that 400 g stands at two thirds. */
const TALL = 620

/** What the log proves; a wider "up to" only once the week can say it. */
function amount({ lower, upper, status }: GuideLine): string {
  const from = formatDec(lower, 0)
  const to = upper === null || status === 'met' || status === 'over' ? from : formatDec(upper, 0)
  return from === to ? from : `${from}–${to}`
}

function reading(line: GuideLine, oily: GuideLine | undefined, past: boolean): [figure: string, note: string] {
  const target = formatDec(line.target, 0)
  const short = Number(line.target) - Number(line.lower)
  if (line.unit === 'g_per_day') return [line.upper === null && line.lower === '0' ? '?' : `${amount(line)} g`, `goal ${target} a day`]
  if (line.kind === 'limit') return [`${amount(line)} ${line.unit}`, `${line.status === 'over' ? 'over the limit of' : 'limit'} ${target}`]
  if (line.unit === 'days') return [`${amount(line)} of ${target}`, past && line.status === 'open' ? 'days, maybe more' : 'days']
  const figure = short < 0 ? `${amount(line)} times` : `${amount(line)} of ${target}`
  if (past && line.status === 'open') return [figure, 'maybe more']
  if (oily && oily.status !== 'met' && short <= 1) return [figure, past ? 'none of them oily' : 'an oily one to go']
  return [figure, short <= 0 ? 'reached' : past ? 'short' : `${short} to go`]
}

function Drawing({ line, family }: { line: GuideLine; family: Family }): ReactNode {
  const today = localDay()
  if (line.kind === 'limit') {
    const width = (value: string | null) => ({ width: `${Math.min(100, (Number(value ?? 0) / Number(line.target)) * 80)}%` })
    return <span className="goal-bar"><i className="goal-maybe" style={width(line.upper)} /><i style={width(line.lower)} /><u /></span>
  }
  if (line.unit === 'times') {
    const full = { fill: '1', slices: [{ name: null, family, group: null, lower: '1', upper: '1', share: '1', foods: 1, fresh: false }] }
    return <span className="guide-plates">{Array.from({ length: Number(line.target) }, (_, n) => <SmallPlate key={n} plate={n < Number(line.lower) ? full : undefined} />)}</span>
  }
  if (line.unit === 'days') return <span className="guide-days">{line.days.map((x) => <i key={x.day} className={Number(x.amount) ? 'on' : x.day > today ? 'next' : undefined} />)}</span>
  return <span className="guide-bars">
    {line.days.map((x) => <i key={x.day} className={x.day === today ? 'open' : undefined} style={{ height: `${Math.min(100, (Number(x.amount) / TALL) * 100)}%` }} />)}
    <u style={{ bottom: `${(Number(line.target) / TALL) * 100}%` }} />
  </span>
}

const weekday = (day: string) => new Date(`${day}T12:00:00`).toLocaleDateString('en-GB', { weekday: 'long' })

/** The week against the French food guide, one drawing a line; a row opens to the foods behind it. */
export function FoodGuide({ guide, past = false }: { guide: { source_url: string; lines: GuideLine[] }; past?: boolean }) {
  const [open, setOpen] = useState<string | null>(null)
  const oily = guide.lines.find((x) => x.key === 'oily_fish')
  return <section className="food-guide" aria-label="French food guide">
    {(['reach', 'limit'] as const).map((kind) => <div key={kind}>
      <h3>{kind === 'reach' ? 'Fill up' : 'Keep low'}</h3>
      {guide.lines.filter((x) => x.kind === kind && x !== oily).map((line) => {
        const [name, family, counts] = ROWS[line.key] ?? [line.key, 'rest', '']
        const [figure, note] = reading(line, line.key === 'fish' ? oily : undefined, past)
        const brought = line.days.filter((x) => x.foods.length > 0)
        return <div key={line.key} className={`guide-row f-${family}`}>
          <button type="button" aria-expanded={open === line.key} onClick={() => setOpen(open === line.key ? null : line.key)}>
            <span>{name}</span>{' '}
            <span aria-hidden="true"><Drawing line={line} family={family} /></span>{' '}
            <span className={line.status === 'over' ? 'over' : undefined}><b>{figure}</b>{' '}<small>{note}</small></span>
          </button>
          {open === line.key && <div className="guide-foods">
            {brought.length > 0 ? <ul>{brought.map((x) => <li key={x.day}><b>{weekday(x.day)}:</b> {x.foods.join(', ')}</li>)}</ul> : <p>None logged.</p>}
            <p>{counts}</p>
          </div>}
        </div>
      })}
    </div>)}
    <p className="soft">Goals from the <a href={guide.source_url} target="_blank" rel="noreferrer">French food guide</a></p>
  </section>
}
