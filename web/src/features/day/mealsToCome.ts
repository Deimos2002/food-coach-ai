import type { DayView, MealType } from '../../lib/types'

/** Each meal and the hour after which it is no longer the next one. */
const UNTIL: [MealType, number][] = [['breakfast', 11], ['lunch', 15], ['snack', 18], ['dinner', 24]]

/** The meals still to eat today, the next one first. */
export function mealsToCome(meals: DayView['meals'], hour: number): MealType[] {
  return UNTIL.filter(([type, until]) => hour < until && !meals.some((m) => m.meal_type === type && (m.skipped || m.items.length > 0)))
    .map(([type]) => type)
}
