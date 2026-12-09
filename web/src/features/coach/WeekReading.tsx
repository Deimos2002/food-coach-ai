import type { ReactNode } from 'react'
import { formatDec } from '../../lib/format'
import type { FactSheet } from '../../lib/types'
import { factFigure } from './factFigure'

export function WeekReading({ sheet, completeDays, children }: { sheet: FactSheet; completeDays: number; children: ReactNode }) {
  const energy = sheet.facts.find((fact) => fact.rule === 'energy_vs_target' && fact.values.target !== undefined)
  const average = energy ? factFigure(energy).figure.replace(' kcal', '') : ''
  const others = sheet.facts.filter((fact) => fact !== energy)
  return <section aria-label="Week in numbers">
    {energy
      ? <p className="reading"><strong key={average} className={average.length > 7 ? 'long' : undefined}>{average}</strong><span>kcal a day on average, target {formatDec(energy.values.target ?? null, 0)}</span></p>
      : <p className="reading"><strong key={completeDays}>{completeDays}</strong><span>of 7 days complete</span></p>}
    {children}
    <dl className="week-figures">
      {others.map((fact) => {
        const { label, figure, note } = factFigure(fact)
        return <div key={fact.id} title={fact.message}><dt>{label}</dt><dd><strong>{figure}</strong> {note}</dd></div>
      })}
    </dl>
    <p className="week-coverage">{sheet.coverage}</p>
  </section>
}
