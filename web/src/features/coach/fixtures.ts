import type { CoachSuggestion, FactSheet, GuideLine, NoteFigureData } from '../../lib/types'

/** One line of the food guide, two servings a week unless told otherwise. */
export const guideLine = (key: string, some: Partial<GuideLine> = {}): GuideLine =>
  ({ key, kind: 'reach', unit: 'times', target: '2', lower: '1', upper: null, status: 'open', foods: [], days: [], ...some })

export const guide = { source_url: 'https://www.mangerbouger.fr', lines: [guideLine('pulses'), guideLine('fish'), guideLine('oily_fish', { lower: '0', target: '1' })] }

export const sheet: FactSheet = {
  schema_version: 1, week: '2026-W42', coverage: '3 complete days; remaining days not logged.',
  days_included: ['2026-10-12', '2026-10-13', '2026-10-14'],
  days_missing: ['2026-10-15', '2026-10-16', '2026-10-17', '2026-10-18'],
  goal: null, trend: null, hash: 'fixture-hash',
  facts: [{
    id: 'F1', rule: 'sugars_daily', claim: 'exceeds',
    values: { recorded_lower: '86', threshold: '50', unit: 'g' },
    days: ['2026-10-14'], card_id: 'anses_sugars',
    message: 'Your recorded sugars reached at least 86 g on Wed 14 Oct.',
    contributors: [{ id: 'C1', name: 'Peach Drink', share: ['1.00', '1.00'],
      additions_undeclared: false, item_refs: [] }], unknown_for: [], additions_undeclared: [],
    swaps: [{ id: 'S1', for: 'C1', name: 'Peach Drink Sugarfree',
      values: { from_lower: '11', to_upper: '0', unit: 'g/100ml', basis: 'catalogue_per_100' } }],
  }],
}

export const ready = {
  status: 'ok' as const,
  review: {
    id: 42, iso_week: '2026-W42', generation_no: 1,
    fact_sheet: sheet, source: 'llm' as const, fallback_reason: null,
    prompt_version: 'v1', created_at: '2026-10-18T12:00:00Z',
    suggestions: [{ kind: 'swap' as const, title: 'Try the sugarfree variant',
      body: 'Consider Peach Drink Sugarfree for your next recorded drink.',
      fact_ids: ['F1'], swap_ids: ['S1'] }] as const,
  },
}

/** The weekly note: a sentence on the week, the one change, a second idea, what to keep. */
const every = [1, 1, 1, 1, 1, 1, 1]
export const drinkFigure = {
  kind: 'drink', family: 'limit', what: 'juice', instead: 'water',
  rows: [{ label: 'Lunch', days: every }, { label: 'Dinner', days: every }],
  next: { label: 'Dinner, next week', row: 'Dinner', days: 3 },
} satisfies NoteFigureData
export const fishFigure = {
  kind: 'food', family: 'fish', what: 'fish',
  rows: [{ label: 'This week', days: [0, 1, 0, 0, 0, 0, 0] }], next: { label: 'Next week', days: 2 },
} satisfies NoteFigureData
export const proteinFigure = {
  kind: 'meals', family: 'rest', what: 'protein', unit: 'g', grows: 'Breakfast',
  rows: [{ label: 'Breakfast', value: '18' }, { label: 'Lunch', value: '41' }, { label: 'Dinner', value: '36' }],
} satisfies NoteFigureData
const mangerBouger = { title: 'Manger Bouger', url: 'https://www.mangerbouger.fr', locator: 'the French food guide' }
export const noted = {
  status: 'ok' as const,
  review: {
    ...ready.review, id: 43, prompt_version: 'v10',
    suggestions: [
      { kind: 'habit', title: 'Water at dinner on 3 days', body: 'On 3 dinners, pour water in place of the juice.',
        when: 'When you set the table for dinner, put the water with lemon on it.',
        why: 'Your log has 14 juices this week, 2.8 litres in all. The French advice is one 200 ml glass a day at most, fruit juice included.',
        opening: 'Water with dinner is not in the log yet, so here is a smaller step.',
        figure: drinkFigure, fact_ids: [], swap_ids: [], sources: [mangerBouger] },
      { kind: 'habit', title: 'Eggs at breakfast', body: 'Have 2 eggs at breakfast on 3 more mornings.', when: null,
        why: 'Protein is at 102 g a day, and your target is 144 g.', figure: proteinFigure, fact_ids: ['F1'], swap_ids: [], sources: [] },
      { kind: 'keep_going', title: 'Keep this going', body: 'Fish went from 1 to 3 meals.', fact_ids: [], swap_ids: [], sources: [] },
    ] satisfies CoachSuggestion[],
  },
}
