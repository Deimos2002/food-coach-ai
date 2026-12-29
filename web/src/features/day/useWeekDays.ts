import { useQueries } from '@tanstack/react-query'
import { getDay } from '../../lib/api'
import { daysOfWeek, localDay, type IsoWeek } from '../../lib/dates'

/** The seven days of a week, Monday first; days to come are not asked for. */
export function useWeekDays(isoWeek: IsoWeek) {
  const days = daysOfWeek(isoWeek)
  const today = localDay()
  const views = useQueries({ queries: days.map((d) => ({ queryKey: ['day', d], queryFn: () => getDay(d), enabled: d <= today })) })
  return days.map((day, n) => ({ day, future: day > today, view: views[n]?.data, loading: views[n]?.isLoading ?? false }))
}
