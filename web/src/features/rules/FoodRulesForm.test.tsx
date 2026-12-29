import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { FoodRulesForm } from './FoodRulesForm'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

it('saves every rule at once, and an allergy brings the label reminder', async () => {
  let body: unknown = null
  server.use(http.put('*/food-rules', async ({ request }) => {
    body = await request.json()
    return HttpResponse.json({ ...(body as object), options: [] })
  }))
  const user = userEvent.setup()
  renderWithProviders(<FoodRulesForm />)
  await user.click(await screen.findByRole('checkbox', { name: 'No pork' }))
  expect(screen.queryByText(/always read the label/)).not.toBeInTheDocument()
  await user.click(screen.getByRole('checkbox', { name: 'milk' }))
  expect(screen.getByText(/always read the label/)).toBeInTheDocument()
  await user.type(screen.getByLabelText('My usual store'), 'Leclerc')
  expect(body).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Save food rules' }))
  await waitFor(() => expect(body).toEqual({ halal: false, no_pork: true, no_alcohol: false, allergens: ['milk'], store: 'Leclerc' }))
  expect(await screen.findByText('Food rules saved')).toBeInTheDocument()
})
