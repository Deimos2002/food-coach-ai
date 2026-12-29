import { useQueries } from '@tanstack/react-query'
import { getDay, getTargets } from '../../lib/api'
import { formatDec, nutrientReading } from '../../lib/format'
import type { DayView, IsoDay, Targets } from '../../lib/types'

export interface DayBar {
  day: IsoDay
  text: string
  /** Shorter text for above the bar, when a range would not fit there. */
  label?: string
  /** Recorded energy, or null when there is nothing to draw (loading, not logged, unknown). */
  value: number | null
  target: number | null
  /** The day is marked complete and every food has an exact energy value. */
  settled: boolean
  logged: boolean
}

export function dayBar(day: IsoDay, view: DayView | undefined, targets: Targets | undefined): DayBar {
  const target = targets?.kcal ?? null
  if (!view || view.status === 'not_logged') return { day, text: view ? '–' : '', value: null, target, settled: false, logged: false }
  const { text, value, exact } = nutrientReading(view.nutrients.energy_kcal, 'kcal')
  const upper = view.nutrients.energy_kcal?.recorded.upper
  const label = text.includes('–') && value !== null && upper ? `≈ ${formatDec(String((value + Number(upper)) / 2), 0)}` : text
  return { day, text, label, value, target, settled: exact && view.status === 'complete', logged: true }
}

/** Energy and target of each day, sharing the per-day cache with the rest of the app. */
export function useDaySeries(days: IsoDay[]) {
  const views = useQueries({ queries: days.map((day) => ({ queryKey: ['day', day], queryFn: () => getDay(day) })) })
  const targets = useQueries({ queries: days.map((day) => ({ queryKey: ['targets', day], queryFn: () => getTargets(day), retry: false })) })
  return { views, targets, bars: days.map((day, i) => dayBar(day, views[i]?.data, targets[i]?.data)) }
}
