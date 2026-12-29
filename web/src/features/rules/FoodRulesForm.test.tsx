import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { FoodRulesForm } from './FoodRulesForm'
import { Shop } from './Shop'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

type Body = { halal: boolean; no_pork: boolean; no_alcohol: boolean; allergens: string[]; store: string | null }
const options = [{ id: 'nuts', label: 'tree nuts' }, { id: 'milk', label: 'milk' }]
/** A server that keeps what it is sent; `fail` makes it refuse. */
function keep(start: Partial<Body> = {}) {
  const state = { saved: { halal: false, no_pork: false, no_alcohol: false, allergens: [], store: null, ...start } as Body, sent: [] as Body[], fail: false }
  server.use(
    http.get('*/food-rules', () => HttpResponse.json({ ...state.saved, options })),
    http.put('*/food-rules', async ({ request }) => {
      const body = await request.json() as Body
      state.sent.push(body)
      if (state.fail) return HttpResponse.json({ detail: 'not saved' }, { status: 500 })
      state.saved = body
      return HttpResponse.json({ ...body, options })
    }),
  )
  return state
}

it('a switch saves at once, and keeps the other rules', async () => {
  const state = keep({ halal: true, allergens: ['milk'], store: 'Leclerc' })
  renderWithProviders(<FoodRulesForm />)
  const pork = await screen.findByRole('switch', { name: 'No pork' })
  expect(screen.getByRole('switch', { name: 'Halal' })).toBeChecked()
  await userEvent.click(pork)
  expect(pork).toBeChecked()
  await waitFor(() => expect(state.sent).toEqual([{ halal: true, no_pork: true, no_alcohol: false, allergens: ['milk'], store: 'Leclerc' }]))
  expect(await screen.findByText('Saved')).toBeInTheDocument()
})

it('two quick changes are both kept, sent one after the other', async () => {
  const state = keep()
  renderWithProviders(<FoodRulesForm />)
  await userEvent.click(await screen.findByRole('switch', { name: 'No pork' }))
  await userEvent.click(screen.getByRole('button', { name: 'milk' }))
  await waitFor(() => expect(state.sent).toHaveLength(2))
  expect(state.sent[1]).toEqual({ halal: false, no_pork: true, no_alcohol: false, allergens: ['milk'], store: null })
  await waitFor(() => expect(screen.getByRole('button', { name: 'milk' })).toHaveAttribute('aria-pressed', 'true'))
})

it('an allergy brings the label reminder', async () => {
  keep()
  renderWithProviders(<FoodRulesForm />)
  const milk = await screen.findByRole('button', { name: 'milk' })
  expect(screen.queryByText(/always read the label/)).not.toBeInTheDocument()
  await userEvent.click(milk)
  expect(milk).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByText(/always read the label/)).toBeInTheDocument()
})

it('a rule that could not be saved goes back to what is in force, and says so', async () => {
  const state = keep()
  state.fail = true
  renderWithProviders(<FoodRulesForm />)
  await userEvent.click(await screen.findByRole('button', { name: 'milk' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Not saved')
  await waitFor(() => expect(screen.getByRole('button', { name: 'milk' })).toHaveAttribute('aria-pressed', 'false'))
})

it('the shop is picked from a list, which keeps one typed before', async () => {
  const state = keep({ store: 'Biocoop' })
  renderWithProviders(<Shop />)
  const shop = await screen.findByRole('combobox', { name: 'My shop' })
  expect(shop).toHaveValue('Biocoop')
  await userEvent.selectOptions(shop, 'Lidl')
  await waitFor(() => expect(state.sent.at(-1)?.store).toBe('Lidl'))
  await userEvent.selectOptions(shop, 'Any shop')
  await waitFor(() => expect(state.sent.at(-1)?.store).toBeNull())
})

it('a shop typed in another case is the one in the list', async () => {
  keep({ store: 'leclerc' })
  renderWithProviders(<Shop />)
  expect(await screen.findByRole('combobox', { name: 'My shop' })).toHaveValue('Leclerc')
  expect(screen.getAllByRole('option', { name: /leclerc/i })).toHaveLength(1)
})
