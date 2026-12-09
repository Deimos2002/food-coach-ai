import { Link } from 'react-router-dom'
import type { DayView, Targets } from '../../lib/types'
import { formatDec, nutrientReading } from '../../lib/format'
import { MacroBar } from '../../ui/MacroBar'
import { DayBars } from './DayBars'
import type { DayBar } from './daySeries'

export function DaySummary({ day, nutrients, targets, bars }: { day: string; nutrients: DayView['nutrients']; targets?: Targets; bars: DayBar[] }) {
  const energy = nutrientReading(nutrients.energy_kcal, 'kcal')
  const target = targets ? formatDec(String(targets.kcal), 0) : null
  const protein = nutrientReading(nutrients.protein, 'g')
  const carbs = nutrientReading(nutrients.carbohydrate, 'g')
  const fat = nutrientReading(nutrients.fat, 'g')
  return <section aria-label="Daily summary">
    <p className="reading">
      <strong key={energy.text} className={energy.text.length > 7 ? 'long' : undefined}>{energy.text}</strong>
      <span>{target === null ? 'kcal' : `of ${target} kcal`}</span>
      {!targets && <Link to="/me">Set your targets</Link>}
    </p>
    <DayBars bars={bars} current={day} />
    <div className="day-macros">
      <MacroBar label="Protein" text={protein.text} value={protein.value} target={targets?.protein_g ?? null} unit="g" tone="protein" />
      <MacroBar label="Carbs" text={carbs.text} value={carbs.value} target={null} unit="g" tone="carbs" />
      <MacroBar label="Fat" text={fat.text} value={fat.value} target={null} unit="g" tone="fat" />
    </div>
  </section>
}
