import { Link } from 'react-router-dom'
import { dateText } from '../../lib/dates'
import { formatDec } from '../../lib/format'
import type { AverageKey, Trends, TrendsWeek } from '../../lib/types'
import { Chart, type ChartPoint } from '../../ui/Chart'

const FIGURES: [key: AverageKey, name: string, kind: 'goal' | 'limit'][] = [
  ['fibre', 'Fibre', 'goal'], ['sugars', 'Sugars', 'limit'], ['saturated_fat', 'Saturated fat', 'limit'], ['salt', 'Salt', 'limit'],
]

/** "24", "20–28" when the week could hold noticeably more, "≥ 24" when a value is missing. */
const reading = ({ lower, upper, sure }: { lower: string; upper?: string | null; sure: boolean }) =>
  (sure ? formatDec(lower) : upper ? `${formatDec(lower)}–${formatDec(upper)}` : `≥ ${formatDec(lower)}`)
const daysText = (n: number) => `${n} complete ${n === 1 ? 'day' : 'days'}`

function Average({ name, kind, target, weeks, of }: { name: string; kind: 'goal' | 'limit'; target: string | null; weeks: TrendsWeek[]; of: AverageKey }) {
  const values = weeks.map((week) => week.averages?.[of] ?? null)
  const goal = target === null ? null : Number(target)
  const top = Math.max(goal ?? 0, ...values.map((x) => Number(x?.upper ?? x?.lower ?? 0)), 1) * 1.18
  const points = values.map((x, n): ChartPoint => ({
    x: n / (weeks.length - 1), y: x && Number(x.lower) / top, open: x?.sure === false,
    title: x ? `${x.sure || x.upper ? reading(x) : `At least ${formatDec(x.lower)}`} g a day` : '',
    note: `Week of ${dateText(weeks[n]!.start)}, ${daysText(weeks[n]!.complete_days)}`,
  }))
  const last = values.findLast((x) => x !== null)
  const lastWeek = weeks.findLast((week) => week.averages)
  const end = points.findLast((p) => p.y !== null)
  return <div>
    <h3>{name}</h3>
    {goal === null ? <Link to="/profile">Set your targets</Link> : <p className="four-goal">{kind} {formatDec(target)} g</p>}
    {last && end && <Chart points={points} label={`${name}: ${last.sure || last.upper ? reading(last) : `at least ${formatDec(last.lower)}`} g a day in the last week with a complete day${target === null ? '' : `, ${kind} ${formatDec(target)} g`}`}>
      {goal !== null && <u style={{ bottom: `${(goal / top) * 100}%` }} />}
      <b className="chart-end" style={{ left: `${end.x * 100}%`, bottom: `${end.y! * 100}%` }}>{reading(last)} g</b>
    </Chart>}
    {lastWeek && <p className="four-goal">{lastWeek === weeks.at(-1) ? 'This week' : `Week of ${dateText(lastWeek.start)}`}: {daysText(lastWeek.complete_days)}</p>}
    <p className="chart-axis"><span>{dateText(weeks[0]!.start, { month: 'short' })}</span><span>now</span></p>
  </div>
}

/** Fibre, sugars, saturated fat and salt: the average complete day of each week, against its goal or limit. */
export function Averages({ weeks, targets }: Pick<Trends, 'weeks' | 'targets'>) {
  if (!weeks.some((week) => week.averages)) {
    return <section aria-label="Daily average, week by week">
      <h2>Daily average, week by week</h2>
      <p>Averages start with your first complete day.</p>
    </section>
  }
  return <section aria-label="Daily average, week by week">
    <h2>Daily average, week by week</h2>
    <div className="four">{FIGURES.map(([key, name, kind]) => <Average key={key} of={key} name={name} kind={kind} target={targets[key]} weeks={weeks} />)}</div>
    {weeks.some((week) => week.averages && FIGURES.some(([key]) => !week.averages![key].sure))
      && <p className="soft open-key"><i className="chart-dot open" />Not exact: an amount was a range, or a food's value was missing. The dot is the low end.</p>}
    <p className="soft">Sugars leave out milk sugars (lactose and galactose), as ANSES does.</p>
    <details className="as-table"><summary>Show as a table</summary><div><table>
      <caption>Daily average over the complete days of each week</caption>
      <thead><tr><th scope="col">Week of</th><th scope="col">Complete days</th>{FIGURES.map(([key, name]) => <th key={key} scope="col">{name}</th>)}</tr></thead>
      <tbody>{weeks.toReversed().map((week) => <tr key={week.start}><th scope="row">{dateText(week.start)}</th><td>{week.complete_days}</td>
        {FIGURES.map(([key]) => { const x = week.averages?.[key]; return <td key={key}>{x ? `${reading(x)} g` : '–'}</td> })}
      </tr>)}</tbody>
    </table></div></details>
  </section>
}
