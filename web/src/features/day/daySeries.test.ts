import { expect, it } from 'vitest'
import { emptyDay } from '../../test/handlers'
import type { DayStatus, DayView } from '../../lib/types'
import { dayBar } from './daySeries'

const targets = { kcal: 2000, maintenance_kcal: 2200, protein_g: 100 }
function view(status: DayStatus, lower: string | null, upper: string | null = lower, unresolved: string[] = []): DayView {
  const day = emptyDay('2026-10-13')
  day.status = status
  Object.assign(day.nutrients.energy_kcal, { recorded: { lower, upper }, unresolved })
  return day
}
const bar = (v?: DayView, t: typeof targets | undefined = targets) => dayBar('2026-10-13', v, t)

it('draws a settled bar only for a complete day with an exact total', () => {
  expect(bar(view('complete', '1800'))).toMatchObject({ value: 1800, settled: true, target: 2000 })
  expect(bar(view('partial', '1800'))).toMatchObject({ value: 1800, settled: false })
  expect(bar(view('complete', '1800', '1900'))).toMatchObject({ value: 1800, settled: false })
})

it('marks a total with an unknown food as a lower bound', () => {
  const b = bar(view('complete', '800', '800', ['Sauce']))
  expect(b).toMatchObject({ text: '≥ 800', value: 800, settled: false })
})

it('never draws a bar for a day that is loading, not logged or unknown', () => {
  expect(bar()).toMatchObject({ text: '', value: null, logged: false })
  expect(bar(view('not_logged', '0'))).toMatchObject({ text: '–', value: null, logged: false })
  expect(bar(view('partial', null))).toMatchObject({ text: '?', value: null, logged: true })
})

it('leaves the target out when there is none', () => {
  expect(dayBar('2026-10-13', view('complete', '1800'), undefined).target).toBeNull()
})

it('writes a range whole for the reader and short above the bar', () => {
  expect(bar(view('partial', '1490', '1669'))).toMatchObject({ text: expect.stringMatching(/^1.?490–1.?669$/), label: expect.stringMatching(/^≈ 1.?580$/) })
})
