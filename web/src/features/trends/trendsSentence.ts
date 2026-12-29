import { dateText } from '../../lib/dates'
import type { AverageKey, IsoDay, Trends } from '../../lib/types'

const NAMES: [AverageKey, string][] = [['fibre', 'fibre'], ['sugars', 'sugar'], ['saturated_fat', 'saturated fat'], ['salt', 'salt']]

/** "October", or "4 January" when that is this month. */
export const sinceText = (day: IsoDay, today: IsoDay) =>
  dateText(day, day.slice(0, 7) === today.slice(0, 7) ? { day: 'numeric', month: 'long' } : { month: 'long' })

/** One sentence on twelve weeks. The server says what has moved, and only when the logged days prove it. */
export function trendsSentence({ since, changes, weeks }: Trends, today: IsoDay): string {
  if (!since) return weeks.some((x) => x.logged) ? 'Too early to say what is changing.' : 'Nothing logged in the last twelve weeks.'
  const moved = (['up', 'down'] as const).flatMap((way) => {
    const names = NAMES.filter(([key]) => changes[key] === way).map(([, name]) => name)
    if (!names.length) return []
    return `${[names.slice(0, -1).join(', '), names.at(-1)].filter(Boolean).join(' and ')} ${names.length > 1 ? 'are' : 'is'} ${way}`
  }).join(' and ')
  return moved ? `${moved[0]!.toUpperCase()}${moved.slice(1)} since ${sinceText(since, today)}.` : `No clear change since ${sinceText(since, today)}.`
}
