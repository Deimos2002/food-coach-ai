import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { handlers } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { MePage } from './MePage'
import { AdvancedPage } from './AdvancedPage'

const server = setupServer(...handlers)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const profile = (goal: string) => http.get('*/profile', () => HttpResponse.json({ sex: 'male', birth_year: 1996, height_cm: '178', activity: '1.2', goal, pace_pct_per_week: '0.5' }))

it('opens on the goal and what it means for a day', async () => {
  server.use(profile('lose'), http.get('*/targets', () => HttpResponse.json({ maintenance_kcal: 2400, kcal: 2100, protein_g: 135 })))
  renderWithProviders(<MePage />)
  expect(await screen.findByRole('heading', { level: 1, name: 'Eat healthier and lose weight.' })).toBeInTheDocument()
  expect(await screen.findByText(/^2\s100 kcal and 135 g of protein a day\.$/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Change goal' })).toHaveAttribute('href', '/profile')
  expect(screen.getByRole('region', { name: 'Your data' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Advanced' })).toHaveAttribute('href', '/me/advanced')
  expect(screen.queryByRole('region', { name: 'Coach ops' })).not.toBeInTheDocument()
})

it('a steady weight needs no mention', async () => {
  server.use(profile('maintain'))
  renderWithProviders(<MePage />)
  expect(await screen.findByRole('heading', { level: 1, name: 'Eat healthier.' })).toBeInTheDocument()
})

it('without a profile, or without a weight, it says what is missing', async () => {
  const first = renderWithProviders(<MePage />)
  expect(await screen.findByRole('link', { name: 'Set your targets' })).toHaveAttribute('href', '/profile')
  first.unmount()
  server.use(profile('maintain'))
  renderWithProviders(<MePage />)
  expect(await screen.findByRole('link', { name: 'Add your weight' })).toHaveAttribute('href', '/profile')
})

it('touching a rule leaves the rest of the page still', async () => {
  let asked = 0
  const rules = { halal: false, no_pork: false, no_alcohol: false, allergens: [] as string[], store: null }
  let saved = 0
  server.use(
    http.get('*/profile', () => { asked++; return HttpResponse.json({ detail: 'no profile' }, { status: 404 }) }),
    http.get('*/food-rules', () => HttpResponse.json({ ...rules, no_pork: saved > 0, options: [] })),
    http.put('*/food-rules', () => { saved++; return HttpResponse.json({ ...rules, no_pork: true, options: [] }) }),
  )
  renderWithProviders(<MePage />)
  await screen.findByRole('link', { name: 'Set your targets' })
  await userEvent.click(await screen.findByRole('switch', { name: 'No pork' }))
  expect(await screen.findByText('Saved')).toBeInTheDocument()
  await new Promise((done) => setTimeout(done, 50))
  expect(asked).toBe(1)
  expect(screen.getByRole('switch', { name: 'No pork' })).toBeChecked()
})

it('shows each saved meal with its plate and foods', async () => {
  server.use(http.get('*/saved-meals', () => HttpResponse.json([{
    id: 1, name: 'Usual breakfast', items: [{ product_id: 1, name: 'Oats', amount: '60', unit: 'g' }, { product_id: 2, name: 'Banana, raw', amount: '120', unit: 'g' }],
    plate: { fill: '0.4', slices: [{ name: 'Banana', family: 'veg', group: 'fruit_veg', lower: '120', upper: '120', share: '1', foods: 1, fresh: false }] },
  }])))
  const { container } = renderWithProviders(<MePage />)
  const meal = await screen.findByRole('link', { name: /Usual breakfast/ })
  expect(meal).toHaveAttribute('href', '/saved')
  expect(meal).toHaveTextContent('Oats, Banana')
  // Sized for one meal: 120 g is about half the radius, not the dot it would be on the day's plate.
  expect(container.querySelector('.small-plate .plate-cut')!.getAttribute('d')).toMatch(/^M0 -49A/)
})

it('says how to save a meal while there is none', async () => {
  renderWithProviders(<MePage />)
  expect(await screen.findByText("None yet. Open a meal's options on Today and choose Save as meal.")).toBeInTheDocument()
})

it('delete all keeps its confirmation and danger style', async () => {
  renderWithProviders(<MePage />)
  const user = userEvent.setup()
  const trigger = screen.getByRole('button', { name: 'Delete all my data' })
  expect(trigger).toHaveClass('ui-button--danger')
  await user.click(trigger)
  const dialog = screen.getByRole('dialog', { name: 'Delete all my data' })
  const confirm = within(dialog).getByRole('button', { name: 'Delete everything' })
  expect(confirm).toHaveClass('ui-button--danger')
  expect(confirm).toBeDisabled()
  await user.type(within(dialog).getByLabelText(/Type DELETE/), 'delete')
  expect(confirm).toBeDisabled()
  await user.clear(within(dialog).getByLabelText(/Type DELETE/))
  await user.type(within(dialog).getByLabelText(/Type DELETE/), 'DELETE')
  expect(confirm).toBeEnabled()
  await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

it('advanced holds aliases, usage stats, coach ops', async () => {
  renderWithProviders(<AdvancedPage />)
  expect(screen.getByRole('heading', { name: 'Advanced' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Aliases/ })).toHaveAttribute('href', '/aliases')
  expect(screen.getByRole('region', { name: 'Usage stats' })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Coach ops' })).toBeInTheDocument()
  expect(await screen.findByText('Calls')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Delete all my data' })).not.toBeInTheDocument()
})
