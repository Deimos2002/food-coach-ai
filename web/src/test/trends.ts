import { addDays } from '../lib/dates'
import type { GuideLine, IsoDay, Trends, TrendsWeek } from '../lib/types'

const LINES: [key: string, kind: GuideLine['kind'], unit: GuideLine['unit'], target: string][] = [
  ['fruit_veg', 'reach', 'g_per_day', '400'], ['pulses', 'reach', 'times', '2'], ['fish', 'reach', 'times', '2'], ['oily_fish', 'reach', 'times', '1'],
  ['wholegrain', 'reach', 'days', '7'], ['nuts', 'reach', 'days', '7'],
  ['processed_meat', 'limit', 'g', '150'], ['red_meat', 'limit', 'g', '500'], ['sugary_drinks', 'limit', 'ml', '1400'],
]

/** A week of `/trends`; `had` gives the amount per food guide line, 0 for the rest. */
export function trendsWeek(start: IsoDay, had: Record<string, string> = {}, rest: Partial<TrendsWeek> = {}): TrendsWeek {
  return {
    iso_week: start, start, logged: true, complete_days: 5,
    guide: LINES.map(([key, kind, unit, target]) => {
      const lower = had[key] ?? '0'
      return { key, kind, unit, target, lower, upper: lower, status: 'open', foods: [] }
    }),
    averages: { fibre: { lower: '20', sure: true }, sugars: { lower: '80', sure: true }, saturated_fat: { lower: '25', sure: true }, salt: { lower: '5.5', sure: true } },
    ...rest,
  }
}

export const emptyWeek = (start: IsoDay) => ({ ...trendsWeek(start), logged: false, complete_days: 0, averages: null })

/** Twelve weeks from 26 October 2026; pass the ones that are not empty, by number. */
export function trends(weeks: Record<number, (start: IsoDay) => TrendsWeek> = {}, rest: Partial<Trends> = {}): Trends {
  return {
    weeks: Array.from({ length: 12 }, (_, n) => (weeks[n] ?? emptyWeek)(addDays('2026-10-26', 7 * n))),
    targets: { fibre: '30', sugars: '100', saturated_fat: '29', salt: '5' }, since: null, changes: {}, ...rest,
  }
}
