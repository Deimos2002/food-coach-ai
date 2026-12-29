import { expect, it } from 'vitest'
import type { MealView } from '../../lib/types'
import { mealsToCome } from './mealsToCome'

const meal = (meal_type: MealView['meal_type'], items = 0, skipped = false): MealView =>
  ({ meal_id: 1, meal_type, skipped, items: Array(items).fill({}) as MealView['items'] })

it('the next meal follows the clock and what is logged', () => {
  expect(mealsToCome([], 8)).toEqual(['breakfast', 'lunch', 'snack', 'dinner'])
  expect(mealsToCome([meal('lunch', 2)], 12)).toEqual(['snack', 'dinner'])
  expect(mealsToCome([meal('snack', 0, true)], 16)).toEqual(['dinner'])
  expect(mealsToCome([meal('dinner', 1)], 20)).toEqual([])
})
