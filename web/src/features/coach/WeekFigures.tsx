import type { FactSheet } from '../../lib/types'
import { factFigure } from './factFigure'

/** The figures the coach reads, there to check with or without its advice. */
export function WeekFigures({ sheet }: { sheet: FactSheet }) {
  if (!sheet.facts.length) return null
  return <details className="week-figures">
    <summary>What your coach reads</summary>
    <dl>
      {sheet.facts.map((fact) => {
        const { label, figure, note } = factFigure(fact)
        return <div key={fact.id} title={fact.message}><dt>{label}</dt><dd><strong>{figure}</strong> {note}</dd></div>
      })}
    </dl>
    <p className="soft">{sheet.coverage}</p>
  </details>
}
