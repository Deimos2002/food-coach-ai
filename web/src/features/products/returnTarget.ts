import { localDay } from '../../lib/dates'
import type { IsoDay } from '../../lib/types'

/**
 * Where to go after a successful create/import. With `?meal=<id>&day=<day>` on the URL
 * (set by the "Create product" link of the Add page), returns to that day, which opens the Add page
 * again on the new product. Without them, the caller goes straight to the product page.
 */
export function returnTarget(
  params: URLSearchParams,
): { path: string; mealId: number; day: IsoDay } | null {
  const mealParam = params.get('meal')
  const day = params.get('day')
  if (!mealParam || !day) return null
  const mealId = Number(mealParam)
  if (!Number.isFinite(mealId)) return null
  const path = day === localDay() ? '/' : `/day/${day}`
  return { path, mealId, day: day as IsoDay }
}
