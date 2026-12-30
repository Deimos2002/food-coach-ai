import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import App from './App'
import { setTokenProvider } from './lib/auth'
import { emptyDay, handlers } from './test/handlers'

const server = setupServer(...handlers,
  http.get('*/week/:week', ({ params }) => HttpResponse.json({
    iso_week: params.week, complete_days: 0,
    fact_sheet: { days_missing: [], coverage: 'No complete days', facts: [] }, cards: [], guide: { source_url: 'https://www.mangerbouger.fr', lines: [] },
  })),
)
beforeAll(() => {
  setTokenProvider({ getToken: async () => 'test-token' })
  server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0])
})
afterEach(() => {
  server.resetHandlers()
  window.history.replaceState(null, '', '/')
})
afterAll(() => server.close())

describe('App shell', () => {
  it('shell shows four destinations', async () => {
    render(<App />)

    expect(screen.getByText('Foodcoach')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Today' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Week' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Trends' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Me' })).toBeInTheDocument()

    expect(within(screen.getByRole('navigation', { name: 'Primary' })).getAllByRole('link')).toHaveLength(4)

    const user = userEvent.setup()
    await user.click(screen.getByRole('link', { name: 'Me' }))

    expect(
      await screen.findByRole('heading', { name: 'Eat healthier.' }),
    ).toBeInTheDocument()
  })
})

it.each([
  ['/coach', '/week', 'Your coach'], ['/week/2026-W42', '/week/2026-W42', 'Your coach'],
  ['/progress', '/trends', 'Weight'], ['/weight', '/trends', 'Weight'], ['/settings', '/me', 'Food rules'],
])('the address %s leads to %s', async (path, to, heading) => {
  window.history.replaceState(null, '', path)
  render(<App />)
  expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument()
  expect(window.location.pathname).toBe(to)
})

it.each([
  ['/', 'Today'], ['/day/2026-10-12', 'Today'],
  ['/week', 'Week'], ['/trends', 'Trends'], ['/me', 'Me'], ['/me/advanced', 'Me'],
  ['/add/2026-10-12/42', 'Today'],
])('active destination has aria-current at %s', (path, name) => {
  window.history.replaceState(null, '', path)
  render(<App />)
  const nav = within(screen.getByRole('navigation', { name: 'Primary' }))
  expect(nav.getByRole('link', { name })).toHaveAttribute('aria-current', 'page')
  expect(nav.getAllByRole('link').filter(link => link.hasAttribute('aria-current'))).toHaveLength(1)
})

it('the Week tab holds the coach', async () => {
  window.history.replaceState(null, '', '/week')
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Your coach' })).toBeInTheDocument()
})

it('advanced route keeps advanced settings available', async () => {
  window.history.replaceState(null, '', '/me/advanced')
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Advanced' })).toBeInTheDocument()
})

it('add route closes back to the same day', async () => {
  window.history.replaceState(null, '', '/add/2026-10-12/42')
  render(<App />)
  expect(screen.getByRole('main', { name: 'Add food' })).toBeInTheDocument()
  await userEvent.setup().click(screen.getByRole('button', { name: 'Done' }))
  expect(await screen.findByRole('button', { name: 'Choose date 2026-10-12' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/day/2026-10-12')
})

it.each(['breakfast', '0', '9007199254740992'])('invalid add meal %s returns to the day', async (meal) => {
  window.history.replaceState(null, '', `/add/2026-10-12/${meal}`)
  render(<App />)
  expect(await screen.findByRole('button', { name: 'Choose date 2026-10-12' })).toBeInTheDocument()
  expect(screen.queryByRole('main', { name: 'Add food' })).not.toBeInTheDocument()
})

it.each(['Done', 'browser back'])('adding then leaving with %s returns to the same day and persisted item', async (leave) => {
  const day = leave === 'Done' ? '2026-10-22' : '2026-10-23'
  let persisted = false
  const item = { item_id: 901, name: 'Pear', requested_product_id: 91, resolved_product_id: 91, profile_revision_id: 1, quantity: { kind: 'recorded', value: '100', lower: '100', upper: '100', unit: 'g', source: 'user_estimate' }, nutrients: {}, logged_at: `${day}T12:00:00Z`, consumed_at: null }
  server.use(http.get('*/search', () => HttpResponse.json([{ product_id: 91, name: 'Pear', brand: null, basis_unit: 'g', portions: [], kcal_per_100: null }])),
    http.post('*/meals/42/items', () => { persisted = true; return HttpResponse.json({ item_id: 901, nutrients: {} }) }),
    http.get(`*/days/${day}`, () => HttpResponse.json({ ...emptyDay(day), meals: [{ meal_id: 42, meal_type: 'lunch', skipped: false, items: persisted ? [item] : [] }] })))
  window.history.replaceState(null, '', `/day/${day}`)
  window.history.pushState(null, '', `/add/${day}/42`)
  render(<App />)
  const user = userEvent.setup()
  await user.type(screen.getByRole('searchbox'), 'pear')
  await user.click(await screen.findByRole('button', { name: 'Add 100 g of Pear' }))
  await screen.findByRole('button', { name: 'Undo Pear' })
  if (leave === 'Done') await user.click(screen.getByRole('button', { name: 'Done' }))
  else window.history.back()
  expect(await screen.findByRole('button', { name: `Choose date ${day}` })).toBeInTheDocument()
  expect(window.location.pathname).toBe(`/day/${day}`)
  expect(await screen.findByText('Pear')).toBeInTheDocument()
  expect(persisted).toBe(true)
})

const lunchLogged = (day: string) => ({ ...emptyDay(day), meals: [{ meal_id: 42, meal_type: 'lunch' as const, skipped: false, items: [] }] })

it('the bar opens Add on the next meal of the day in view, and reuses its meal', async () => {
  // A past day has no clock: its first meal without food comes next. Breakfast does not exist yet.
  const created: unknown[] = []
  server.use(
    http.get('*/days/:day', ({ params }) => HttpResponse.json(lunchLogged(String(params.day)))),
    http.post('*/meals', async ({ request }) => { created.push(await request.json()); return HttpResponse.json({ meal_id: 77 }) }),
  )
  window.history.replaceState(null, '', '/day/2026-10-12')
  render(<App />)
  await userEvent.setup().click(screen.getByRole('button', { name: 'What did you eat?' }))
  expect(await screen.findByRole('main', { name: 'Add food' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/add/2026-10-12/77')
  expect(created).toEqual([{ day: '2026-10-12', meal_type: 'breakfast' }])
  expect(screen.queryByRole('button', { name: 'What did you eat?' })).not.toBeInTheDocument()
})

it('the scan button goes straight to the camera', async () => {
  server.use(http.post('*/meals', () => HttpResponse.json({ meal_id: 77 })))
  window.history.replaceState(null, '', '/me')
  render(<App />)
  await userEvent.setup().click(screen.getByRole('button', { name: 'Scan a barcode' }))
  expect(await screen.findByRole('region', { name: 'Scan a barcode' })).toBeInTheDocument()
})

it('says so when the bar cannot open a meal', async () => {
  server.use(http.post('*/meals', () => HttpResponse.json({ detail: 'no room' }, { status: 500 })))
  window.history.replaceState(null, '', '/day/2026-10-12')
  render(<App />)
  await userEvent.setup().click(screen.getByRole('button', { name: 'What did you eat?' }))
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(window.location.pathname).toBe('/day/2026-10-12')
})

it('Add can switch to another meal without losing what was typed', async () => {
  const created: unknown[] = []
  server.use(
    http.get('*/days/:day', ({ params }) => HttpResponse.json(lunchLogged(String(params.day)))),
    http.post('*/meals', async ({ request }) => { created.push(await request.json()); return HttpResponse.json({ meal_id: 78 }) }),
  )
  window.history.replaceState(null, '', '/add/2026-10-12/42')
  render(<App />)
  const user = userEvent.setup()
  await user.type(screen.getByRole('searchbox'), 'pear')
  expect(await screen.findByRole('button', { name: 'Lunch' })).toHaveAttribute('aria-pressed', 'true')
  await user.click(screen.getByRole('button', { name: 'Dinner' }))
  await waitFor(() => expect(window.location.pathname).toBe('/add/2026-10-12/78'))
  expect(created).toEqual([{ day: '2026-10-12', meal_type: 'dinner' }])
  expect(screen.getByRole('searchbox')).toHaveValue('pear')
})

it('the saved list of a meal opens on the Add page', async () => {
  server.use(
    http.get('*/days/:day', ({ params }) => HttpResponse.json(lunchLogged(String(params.day)))),
    http.get('*/saved-meals', () => HttpResponse.json([{ id: 3, name: 'Lunch combo', plate: { fill: '0', slices: [] }, items: [] }])),
  )
  window.history.replaceState(null, '', '/day/2026-10-12')
  render(<App />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Meal options' }))
  await user.click(screen.getByRole('link', { name: 'Add saved meal' }))
  expect(await screen.findByRole('main', { name: 'Add food' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/add/2026-10-12/42')
  expect(await screen.findByRole('button', { name: 'Lunch combo' })).toBeInTheDocument()
})
