import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import type { MealView } from '../../lib/types'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { mealsToCome } from './mealsToCome'
import { NextMeal } from './NextMeal'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const meal = (meal_type: MealView['meal_type'], items = 0, skipped = false): MealView =>
  ({ meal_id: 1, meal_type, skipped, items: Array(items).fill({}) as MealView['items'] })

it('the next meal follows the clock and what is logged', () => {
  expect(mealsToCome([], 8)).toEqual(['breakfast', 'lunch', 'snack', 'dinner'])
  expect(mealsToCome([meal('lunch', 2)], 12)).toEqual(['snack', 'dinner'])
  expect(mealsToCome([meal('snack', 0, true)], 16)).toEqual(['dinner'])
  expect(mealsToCome([meal('dinner', 1)], 20)).toEqual([])
})

it('an idea opens at its serving size and logs into a new meal', async () => {
  const sent: unknown[] = []
  server.use(
    http.get('*/suggestions', ({ request }) => HttpResponse.json({
      meal_kcal: '700', left_out: 34,
      suggestions: new URL(request.url).searchParams.get('meal') === 'dinner' ? [{
        template_id: 5, name: 'Salmon, lentils', scale: '1.25', kcal: '690',
        reasons: ['Fish: makes 1 of 2 this week.'], cautions: ['Its salt is not fully known.'],
      }] : [],
    })),
    http.post('*/meals', () => HttpResponse.json({ meal_id: 77 })),
    http.get('*/meal-templates/5', () => HttpResponse.json({
      id: 5, name: 'Saumon', name_en: 'Salmon, lentils', cuisine: 'Everyday', chain: null, estimate: true, source_url: null, totals: {},
      items: [{ product_id: 1, name: 'Saumon', name_en: 'Salmon', grams: '130', nutrients: {} }, { product_id: 2, name: 'Lentilles', name_en: 'Lentils', grams: '150', nutrients: {} }],
      rules: { status: 'ok', reasons: [], notes: ['choose halal meat'] },
    })),
    http.post('*/meals/77/items', async ({ request }) => {
      sent.push(await request.json())
      return HttpResponse.json({ item_id: sent.length, nutrients: {} })
    }),
  )
  const user = userEvent.setup()
  renderWithProviders(<NextMeal day="2026-12-29" meals={[]} hour={19} />)
  expect(await screen.findByText('Fish: makes 1 of 2 this week.')).toBeInTheDocument()
  expect(screen.getByText('690 kcal, 1,25 servings')).toBeInTheDocument()
  expect(screen.getByText('34 dishes left out by your food rules')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /Salmon, lentils/ }))
  expect(await screen.findByLabelText('Grams of Salmon')).toHaveValue('163')
  expect(screen.getByRole('note')).toHaveTextContent('Fits your food rules: choose halal meat')
  await user.click(screen.getByRole('button', { name: 'Add' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(sent).toEqual([
    { product_id: 1, amount: '163', unit: 'g', quantity_source: 'user_estimate', dish: 'Salmon, lentils' },
    { product_id: 2, amount: '188', unit: 'g', quantity_source: 'user_estimate', dish: 'Salmon, lentils' },
  ])
})
