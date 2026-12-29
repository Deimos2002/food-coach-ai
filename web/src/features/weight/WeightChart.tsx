import { addDays, dateText } from '../../lib/dates'
import { formatDec } from '../../lib/format'
import type { IsoDay, WeightTrendPoint } from '../../lib/types'
import { Chart } from '../../ui/Chart'

const nth = (day: IsoDay) => Date.parse(day) / 86_400_000

/** The trend as a line over every weigh-in. `points`: at least one, oldest first, without the ones left out. */
export function WeightChart({ points }: { points: WeightTrendPoint[] }) {
  const [first, last] = [points[0]!, points.at(-1)!]
  const span = Math.max(1, nth(last.day) - nth(first.day))
  const values = points.flatMap((p) => [Number(p.kg), Number(p.trend)])
  const low = Math.floor(Math.min(...values))
  const high = Math.max(low + 1, Math.ceil(Math.max(...values)))
  const step = high - low <= 6 ? 1 : high - low <= 15 ? 2 : 5
  const x = (day: IsoDay) => (points.length === 1 ? 1 : (nth(day) - nth(first.day)) / span)
  const y = (kg: string | number) => (Number(kg) - low) / (high - low)
  const lines = Array.from({ length: Math.floor(high / step) - Math.ceil(low / step) + 1 }, (_, n) => (Math.ceil(low / step) + n) * step)
  const months = Array.from({ length: span + 1 }, (_, n) => addDays(first.day, n)).filter((day) => day.endsWith('-01') && x(day) < .95)
  return <>
    <Chart className="weight-chart" label={`Weight trend: ${formatDec(first.trend)} kg on ${dateText(first.day)}, ${formatDec(last.trend)} kg on ${dateText(last.day)}`}
      points={points.map((p) => ({ x: x(p.day), y: y(p.trend), title: `${formatDec(p.trend)} kg`, note: `${dateText(p.day)}, weighed ${formatDec(p.kg)}` }))}>
      {lines.map((kg) => <u key={kg} style={{ bottom: `${y(kg) * 100}%` }}><span>{kg}</span></u>)}
      {points.map((p) => <i key={p.day} className="weigh-in" style={{ left: `${x(p.day) * 100}%`, bottom: `${y(p.kg) * 100}%` }} />)}
    </Chart>
    <p className="weight-axis">{months.length
      ? months.map((day) => <span key={day} style={{ left: `${x(day) * 100}%` }}>{dateText(day, { month: 'short' })}</span>)
      : span > 1 && <span>{dateText(first.day)}</span>}</p>
    <ul className="weight-key"><li><i className="line" />Trend</li><li><i className="weigh-in" />Each weigh-in</li></ul>
  </>
}
