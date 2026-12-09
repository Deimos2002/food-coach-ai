import { expect, it } from 'vitest'
import type { Fact } from '../../lib/types'
import { sheet } from './fixtures'
import { factFigure } from './factFigure'

const fact = (rule: string, claim: string, values: Record<string, string>): Fact => ({ ...sheet.facts[0]!, rule, claim, values })

it('says what each weekly number stands for', () => {
  expect(factFigure(fact('protein_vs_target', 'below', { recorded_lower: '101', recorded_upper: '104', target: '116', unit: 'g' })))
    .toEqual({ label: 'Protein', figure: '101–104 g', note: 'a day on average, target 116 g' })
  expect(factFigure(fact('protein_vs_target', 'below', { recorded_lower: '101', recorded_upper: '102', target: '116', unit: 'g' })).figure).toBe('≈ 102 g')
  expect(factFigure(fact('sugars_daily', 'exceeds', { recorded_lower: '74', threshold: '53.2', unit: 'g', days_exceeding: '7' })))
    .toEqual({ label: 'Total sugars', figure: '≥ 74 g', note: 'on the highest day, limit 53,2 g. Over on 7 days' })
  expect(factFigure(fact('salt_daily', 'within', { recorded_upper: '3.3', threshold: '5', unit: 'g' })))
    .toEqual({ label: 'Salt', figure: '≤ 3,3 g', note: 'on the highest day, limit 5 g' })
  expect(factFigure(fact('salt_daily', 'cannot_tell', { unit: 'g' }))).toEqual({ label: 'Salt', figure: '?', note: "Can't tell yet" })
})
