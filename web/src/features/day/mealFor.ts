import { createMeal } from '../../lib/api'
import type { DayView, IsoDay, MealType } from '../../lib/types'

export const MEAL_TYPES: MealType[] = ['breakfast', 'lunch', 'snack', 'dinner']
export const MEAL_NAMES: Record<MealType, string> = { breakfast: 'Breakfast', lunch: 'Lunch', snack: 'Snack', dinner: 'Dinner' }

/** The id of the day's meal of this type; `POST /meals` always makes a new one, so look first. */
export const mealFor = async (day: IsoDay, type: MealType, meals: DayView['meals']): Promise<number> =>
  meals.find((m) => m.meal_type === type)?.meal_id ?? (await createMeal(day, type)).meal_id
