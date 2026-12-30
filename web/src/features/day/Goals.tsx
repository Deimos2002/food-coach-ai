import { Link } from 'react-router-dom'
import { formatDec } from '../../lib/format'
import type { DayGoals, GoalLine } from '../../lib/types'

const NAMES: Record<GoalLine['key'], string> = {
  fruit_veg: 'Fruit, veg', fibre: 'Fibre', protein: 'Protein', sugars: 'Sugars*', saturated_fat: 'Saturated fat', salt: 'Salt',
}

/** The goal stands at 80% of the row, so a passed limit has room to show. */
const width = (value: string | null, target: string) => ({ width: `${Math.min(100, (Number(value ?? 0) / Number(target)) * 80)}%` })
const figure = (d: string) => formatDec(d, 1)

function reading({ lower, upper }: GoalLine) {
  if (upper === null) return `≥ ${figure(lower)}`
  return lower === upper ? figure(lower) : `${figure(lower)}–${figure(upper)}`
}

function Row({ line, tried }: { line: GoalLine; tried?: GoalLine }) {
  const now = tried ?? line
  const target = line.target!
  const changes = tried && tried.lower !== line.lower
  return <li className={line.key === 'fruit_veg' ? 'f-veg' : undefined}>
    <span>{NAMES[line.key]}</span>
    <span className="goal-bar" aria-hidden="true">
      {changes ? <i className="goal-new" style={width(tried.lower, target)} /> : <i className="goal-maybe" style={width(now.upper, target)} />}
      <i style={width(line.lower, target)} /><u />
    </span>
    <span className="goal-value">{changes ? <>{figure(line.lower)} → <b>{figure(tried.lower)}</b></> : <b>{reading(now)}</b>} of {figure(target)} {line.unit}
      {now.status === 'over' && ', over'}{now.status === 'met' && <> <span role="img" aria-label="reached">✓</span></>}</span>
  </li>
}

/** The six daily goals as bars: three to fill up, three to keep low. */
export function Goals({ title, goals, tried }: { title: string; goals: DayGoals; tried?: DayGoals }) {
  const rows = (kind: GoalLine['kind']) => goals.lines.filter((x) => x.kind === kind && x.target !== null)
    .map((x) => <Row key={x.key} line={x} tried={tried?.lines.find((y) => y.key === x.key)} />)
  const without = goals.lines.filter((x) => x.target === null).map((x) => NAMES[x.key].toLowerCase().replace('*', ''))
  return <section className="goals" aria-label="Goals">
    <h2>{title}</h2>
    <h3>Fill up</h3><ul>{rows('reach')}</ul>
    <h3>Keep low</h3><ul>{rows('limit')}</ul>
    <p className="soft">* Without milk sugars (lactose and galactose), as ANSES counts them. A label counts them all.</p>
    {goals.withheld ? <p className="soft">{goals.withheld}</p>
      : without.length > 0 && <p className="soft"><Link to="/profile">Set your targets</Link> to see {without.join(' and ')}.</p>}
  </section>
}

/** "About 1 580 of 2 170 kcal, 590 left", and the same as one thin bar. A food being tried never changes what was logged: it is told beside it. */
export function EnergyLine({ energy, tried, today }: { energy: DayGoals['energy']; tried?: DayGoals['energy']; today: boolean }) {
  const { eaten, target, left, sure } = energy
  const share = (value: string) => ({ width: `${Math.min(100, (Number(value) / Number(target)) * 100)}%` })
  return <>
    <p className="energy"><b>{sure ? 'About' : 'At least'} {formatDec(eaten, 0)}</b> {target !== null && `of ${formatDec(target, 0)} `}kcal{tried ? `, about ${formatDec(tried.eaten, 0)} with this` : today && left !== null && left !== '0' && `, ${sure ? '' : 'up to '}${formatDec(left, 0)} left`}</p>
    {target !== null && <div className="energy-bar" aria-hidden="true">{tried && <i className="goal-new" style={share(tried.eaten)} />}<i style={share(energy.eaten)} /></div>}
  </>
}
