import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { handlers } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import type { MealView, SearchResult } from '../../lib/types'
import { MealCard } from '../day/MealCard'
import { AliasesPage } from './AliasesPage'
import { SavedMealsPage } from './SavedMealsPage'

const server = setupServer(...handlers)
// Cast works around msw's deep-partial option typing; behaviour is msw's strict mode.
beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function meal(): MealView {
  return {
    meal_id: 7,
    meal_type: 'breakfast',
    skipped: false,
    items: [
      {
        item_id: 1,
        name: 'Oats',
        requested_product_id: 11,
        resolved_product_id: 11,
        profile_revision_id: 1,
        quantity: { kind: 'recorded', value: '40', lower: null, upper: null, unit: 'g', source: 'weighed' },
        nutrients: {},
        logged_at: '2026-10-13T08:00:00Z',
        consumed_at: null,
      },
    ],
  }
}

function renderMealCard() {
  return renderWithProviders(
    <MealCard mealType="breakfast" meal={meal()} day="2026-10-13" onAdd={() => {}} onSetSkipped={() => {}} />,
  )
}

describe('saved meals and aliases', () => {
  it('save_meal_from_items', async () => {
    let body: unknown = null
    server.use(
      http.post('*/saved-meals', async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ saved_meal_id: 9 })
      }),
    )
    renderMealCard()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Meal options' }))
    await user.click(screen.getByRole('button', { name: 'Save as meal' }))
    await user.type(screen.getByLabelText('Name'), 'My breakfast')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(body).toEqual({
        name: 'My breakfast',
        items: [{ product_id: 11, amount: '40', unit: 'g' }],
      }),
    )
  })

  it('alias_create_uses_search_pick', async () => {
    const result: SearchResult = {
      product_id: 42,
      name: 'Cheddar cheese',
      brand: null,
      basis_unit: 'g',
      portions: [],
      kcal_per_100: '400',
    }
    let body: unknown = null
    server.use(
      http.get('*/search', () => HttpResponse.json([result])),
      http.get('*/recent-items', () => HttpResponse.json([])),
      http.post('*/aliases', async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ alias_id: 1 })
      }),
    )
    renderWithProviders(<AliasesPage />)
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'New alias' }))
    expect(screen.getByLabelText('Alias text')).toHaveFocus()
    await user.type(screen.getByLabelText('Alias text'), 'cheddar')
    await user.type(screen.getByRole('searchbox', { name: 'Search food' }), 'chedd')
    await user.click(await screen.findByRole('button', { name: /Cheddar cheese/ }))
    await user.click(screen.getByRole('button', { name: 'Save alias' }))
    await waitFor(() => expect(body).toEqual({ text: 'cheddar', product_id: 42 }))
  })

  it('alias list shows suspended aliases', async () => {
    server.use(
      http.get('*/aliases', () =>
        HttpResponse.json([{ id: 1, text: 'cheddar', product_id: 42, suspended: true }]),
      ),
    )
    renderWithProviders(<AliasesPage />)
    expect(await screen.findByText('cheddar')).toBeInTheDocument()
    expect(screen.getByText('Suspended')).toBeInTheDocument()
  })
})

it('lists each saved meal with its plate, and its foods with their marks and amounts', async () => {
  server.use(http.get('*/saved-meals', () => HttpResponse.json([{ id: 3, name: 'Lunch combo',
    plate: { fill: '0.4', slices: [{ name: 'Rice', family: 'rest', group: 'refined_grain', lower: '150', upper: '150', share: '1', foods: 1, fresh: false }] },
    items: [{ product_id: 5, name: 'Rice', amount: '150.5', unit: 'g', family: 'rest', group: 'refined_grain' }] }])))
  renderWithProviders(<SavedMealsPage />)
  const meal = (await screen.findByRole('heading', { level: 2, name: 'Lunch combo' })).closest('section')!
  expect(meal.querySelector('.small-plate .plate-cut')).toBeInTheDocument()
  const rice = within(meal).getByRole('listitem')
  expect(rice).toHaveTextContent('Rice 150,5 g')
  expect(rice.querySelector('.food-mark')).toBeInTheDocument()
})

it('shows what a meal is saved with, over the page', async () => {
  renderMealCard()
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Meal options' }))
  await user.click(screen.getByRole('button', { name: 'Save as meal' }))
  const dialog = screen.getByRole('dialog', { name: 'Save as meal' })
  expect(dialog).toHaveClass('side-panel')
  expect(within(dialog).getByRole('listitem')).toHaveTextContent('Oats 40 g')
  expect(within(dialog).getByLabelText('Name')).toHaveFocus()
})
