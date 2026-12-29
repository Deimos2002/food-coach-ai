import { formatDec } from '../../lib/format'
import type { GoalLine } from '../../lib/types'

const GAINS = { fruit_veg: 'fruit and veg', fibre: 'fibre', protein: 'protein' } as const

/** What a dish or a food brings to the goals to reach: "Fibre 12 → 24 g". */
export function gains(now: GoalLine[], then: GoalLine[]): string {
  const parts = Object.entries(GAINS).flatMap(([key, name]) => {
    const [before, after] = [now, then].map((lines) => lines.find((x) => x.key === key))
    return before && after && before.lower !== after.lower ? [`${name} ${formatDec(before.lower, 0)} → ${formatDec(after.lower, 0)}\u00a0g`] : []
  }).join(', ')
  return parts && `${parts[0]!.toUpperCase()}${parts.slice(1)}`
}
