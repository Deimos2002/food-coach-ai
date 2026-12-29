import { formatDec } from '../../lib/format'
import type { GuideLine } from '../../lib/types'

const LABELS: Record<string, string> = {
  fruit_veg: 'Fruit and vegetables', pulses: 'Lentils, beans, chickpeas', fish: 'Fish', oily_fish: 'Oily fish',
  wholegrain: 'Wholegrain foods', nuts: 'Unsalted nuts', processed_meat: 'Processed meat', red_meat: 'Red meat',
  sugary_drinks: 'Sugary drinks and juice',
}
const UNITS = { times: 'times', days: 'days', g_per_day: 'g a day on average', g: 'g', ml: 'ml' }
const STATUS = { met: 'Reached', not_met: 'Not reached', over: 'Over the limit', within: 'Within the limit', open: 'So far' }

/** What the log proves; a wider "up to" only once the week can say it. */
function amount(line: GuideLine): string {
  const lower = formatDec(line.lower, 0)
  const upper = line.upper === null || line.status === 'met' || line.status === 'over' ? lower : formatDec(line.upper, 0)
  return lower === upper ? lower : `${lower}–${upper}`
}

/** The week against the French food guide (mangerbouger.fr), line by line. */
export function FoodGuide({ guide, past = false }: { guide: { source_url: string; lines: GuideLine[] }; past?: boolean }) {
  return <section className="food-guide" aria-label="French food guide">
    <h2>French food guide</h2>
    {(['reach', 'limit'] as const).map((kind) => <div key={kind}>
      <h3>{kind === 'reach' ? 'Eat enough of' : 'Keep under'}</h3>
      <dl>
        {guide.lines.filter((line) => line.kind === kind).map((line) => <div key={line.key} className={`guide-${line.status}`} title={line.foods.join(', ') || undefined}>
          <dt>{LABELS[line.key] ?? line.key}</dt>
          <dd><strong>{amount(line)}</strong>{kind === 'reach' ? ' of ' : ` ${UNITS[line.unit]}, limit `}{formatDec(line.target, 0)} {line.unit === 'times' && line.target === '1' ? 'time' : UNITS[line.unit]}</dd>
          <dd>{past && line.status === 'open' ? "Can't tell" : STATUS[line.status]}</dd>
        </div>)}
      </dl>
    </div>)}
    <p><a href={guide.source_url} target="_blank" rel="noreferrer">Official advice on mangerbouger.fr</a></p>
  </section>
}
