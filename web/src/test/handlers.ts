// Shared MSW fixtures and default handlers. Shapes follow real dev-backend responses (see types.ts).
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import type { DayPicture, DayView, GoalLine, Nutrient, NutrientState } from '../lib/types'

export const NUTRIENTS: Nutrient[] = [
  'energy_kcal',
  'protein',
  'carbohydrate',
  'sugars',
  'fat',
  'saturated_fat',
  'fibre',
  'salt',
  'caffeine',
  'alcohol',
  'polyols',
  'erythritol',
]

export function emptyNutrientState(): NutrientState {
  return {
    recorded: { lower: '0', upper: '0' },
    unresolved: [],
    unquantified: [],
    additions_undeclared: [],
    fields_complete: true,
    log_complete: false,
  }
}

/** The six goal lines of a day with nothing in it; pass what differs, by key. */
export function goalLines(changes: Partial<Record<GoalLine['key'], Partial<GoalLine>>> = {}): GoalLine[] {
  const line = (key: GoalLine['key'], kind: GoalLine['kind'], target: string): GoalLine =>
    ({ key, kind, unit: 'g', target, lower: '0', upper: '0', left: target, status: 'open', sure: true, ...changes[key] })
  return [
    line('fruit_veg', 'reach', '400'), line('fibre', 'reach', '30'), line('protein', 'reach', '122'),
    line('sugars', 'limit', '100'), line('saturated_fat', 'limit', '29'), line('salt', 'limit', '5'),
  ]
}

export function emptyPicture(): DayPicture {
  return {
    plate: { fill: '0', slices: [] },
    goals: { energy: { eaten: '0', target: '2170', left: '2170', sure: true }, lines: goalLines() },
  }
}

export function emptyDay(day: string): DayView {
  return {
    ...emptyPicture(),
    day,
    status: 'not_logged',
    completed_at: null,
    meals: [],
    nutrients: Object.fromEntries(NUTRIENTS.map((n) => [n, emptyNutrientState()])) as DayView['nutrients'],
  }
}

export const handlers = [
  http.get('*/targets', () => HttpResponse.json({ detail: 'no profile set' }, { status: 404 })),
  http.get('*/days/:day', ({ params }) => HttpResponse.json(emptyDay(String(params.day)))),
  http.get('*/cards', () => HttpResponse.json([])),
  http.post('*/days/:day/try', () => HttpResponse.json(emptyPicture())),
  http.get('*/recent-items', () => HttpResponse.json([])),
  http.get('*/saved-meals', () => HttpResponse.json([])),
  http.get('*/aliases', () => HttpResponse.json([])),
  http.get('*/search', () => HttpResponse.json([])),
  http.get('*/weights/trend', () => HttpResponse.json([])),
  http.get('*/food-rules', () => HttpResponse.json({ halal: false, no_pork: false, no_alcohol: false, allergens: [], store: null, options: [{ id: 'nuts', label: 'nuts' }, { id: 'milk', label: 'milk' }] })),
  http.get('*/suggestions', () => HttpResponse.json({ meal_kcal: null, left_out: 0, suggestions: [] })),
  http.post('*/parse', () => HttpResponse.json([])),
  http.get('*/products/:id', () => HttpResponse.json({ detail: 'not found' }, { status: 404 })),
  http.get('*/profile', () => HttpResponse.json({ detail: 'no profile set' }, { status: 404 })),
  // Week and Settings now mount coach readers. Keep shared fixtures explicit;
  // coach mutations still require a test-specific handler under strict MSW.
  http.get('*/coach/weeks/:week', () => HttpResponse.json({ detail: 'no review for this week' }, { status: 404 })),
  http.get('*/coach/today', () => HttpResponse.json({ iso_week: '2026-W42', complete_days: 0, review: null })),
  http.get('*/coach/ops', () => HttpResponse.json({
    calls: 0, spent_eur: '0', cap_eur: '2', first_try_pass_rate: null,
    fallback_rate: null, p50_ms: null, p95_ms: null,
  })),
]

export const server = setupServer(...handlers)
