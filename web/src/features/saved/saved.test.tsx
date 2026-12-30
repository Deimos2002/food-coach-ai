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

it('takes a food out of a saved meal, puts it back on Undo, and keeps the last one', async () => {
  const food = (product_id: number, name: string) => ({ product_id, name, amount: '150.5', unit: 'g' })
  const all = [food(5, 'Rice, white'), food(6, 'Chicken'), food(7, 'Rice, white')]
  let items = all
  let fail = false
  const sent: unknown[] = []
  server.use(
    http.get('*/saved-meals', () => HttpResponse.json([{ id: 3, name: 'Lunch combo', plate: { fill: '0', slices: [] }, items }])),
    http.put('*/saved-meals/3/items', async ({ request }) => {
      if (fail) return HttpResponse.json({ detail: 'not saved' }, { status: 503 })
      const body = await request.json() as { items: { product_id: number }[] }
      sent.push(body)
      items = body.items.map((x) => all.find((y) => y.product_id === x.product_id)!)
      return HttpResponse.json({ saved_meal_id: 3 })
    }),
  )
  renderWithProviders(<SavedMealsPage />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Remove Chicken from Lunch combo' }))
  await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(2))
  expect(sent[0]).toEqual({ items: [{ product_id: 5, amount: '150.5', unit: 'g' }, { product_id: 7, amount: '150.5', unit: 'g' }] })
  expect(screen.getByText('Removed Chicken')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Undo' }))
  await waitFor(() => expect(screen.getAllByRole('listitem').map((x) => x.textContent)).toEqual(['Rice, white 150,5 g', 'Chicken 150,5 g', 'Rice, white 150,5 g']))
  expect(screen.queryByText('Removed Chicken')).not.toBeInTheDocument()

  fail = true
  await user.click(screen.getByRole('button', { name: 'Remove Chicken from Lunch combo' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('not saved')
  expect(screen.getAllByRole('listitem')).toHaveLength(3)

  fail = false
  await user.click(screen.getAllByRole('button', { name: /^Remove/ })[0]!)
  await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(2))
  await user.click(screen.getAllByRole('button', { name: /^Remove/ })[0]!)
  await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(1))
  expect(screen.queryByRole('button', { name: /^Remove/ })).not.toBeInTheDocument()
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
