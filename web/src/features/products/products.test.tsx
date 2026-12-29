import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { cleanup, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { Route, Routes, useLocation } from 'react-router-dom'
import { renderWithProviders } from '../../test/render'
import { emptyDay, goalLines, server } from '../../test/handlers'
import type { Product } from '../../lib/types'
import { NewProductForm } from './NewProductForm'
import { OffImport } from './OffImport'
import { ProductPage } from './ProductPage'

/** Reports where it was routed to and with what state, for asserting the return-to-day fix. */
function LocationProbe() {
  const location = useLocation()
  return <p data-testid="probe">{JSON.stringify({ pathname: location.pathname, state: location.state })}</p>
}

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => { cleanup(); server.resetHandlers() })
afterAll(() => server.close())

function product(owner: 'user' | 'catalogue' = 'user'): Product {
  return {
    product_id: 7, owner, name: 'Soup', brand: null, kind: 'dish', basis_unit: 'g',
    includes_cooking_additions: 'unanswered', portions: [],
    values: { salt: { known: true, lower: '1', upper: '2', qualifier: 'none', source: 'manual', verification: 'user_verified' } } as Product['values'],
    revisions: [{ id: 9, status: 'pending_review', created_at: '2026-10-13T12:00:00Z' }],
    pending_reviews: [9],
    overrides: [{ id: 11, version: 1, nutrient: 'salt', value: { known: false, lower: null, upper: null, qualifier: 'none' }, pinned_revision_id: 8, retain_across_revisions: false, needs_reconfirm: true }],
  }
}

function detail(data = product()) {
  server.use(http.get('*/products/7', () => HttpResponse.json(data)))
  return renderWithProviders(<Routes><Route path="/products/:id" element={<ProductPage />} /></Routes>, { route: '/products/7' })
}

it('empty_nutrient_is_sent_unknown_not_zero', async () => {
  let body: unknown
  server.use(http.post('*/products', async ({ request }) => {
    body = await request.json()
    return HttpResponse.json({ product_id: 7 }, { status: 201 })
  }))
  renderWithProviders(<NewProductForm />)
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Name'), 'Soup')
  expect(screen.getByLabelText('Salt per 100 g')).toHaveValue('')
  await user.click(screen.getByRole('button', { name: 'Create product' }))
  await waitFor(() => expect(body).toBeDefined())
  expect(body).toMatchObject({ name: 'Soup', kind: 'product', basis_unit: 'g', values: { salt: null, caffeine: null } })
})

it('dish_asks_cooking_additions', async () => {
  let body: unknown
  server.use(http.post('*/products', async ({ request }) => {
    body = await request.json()
    return HttpResponse.json({ product_id: 7 }, { status: 201 })
  }))
  renderWithProviders(<NewProductForm />)
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Name'), 'Soup')
  await user.click(screen.getByRole('button', { name: 'A dish I cook' }))
  await user.click(within(screen.getByRole('group', { name: 'Does this include cooking oil and salt?' })).getByRole('button', { name: 'Yes' }))
  await user.click(screen.getByRole('button', { name: 'Create product' }))
  await waitFor(() => expect(body).toMatchObject({ kind: 'dish', includes_cooking_additions: 'yes' }))
})

it('off_import_needs_basis_prompts_then_retries', async () => {
  const bases: (string | null)[] = []
  server.use(http.post('*/products/import-off/123', ({ request }) => {
    const basis = new URL(request.url).searchParams.get('basis')
    bases.push(basis)
    return basis ? HttpResponse.json({ product_id: 7 }) : HttpResponse.json({ detail: 'needs basis', needs_basis: true }, { status: 409 })
  }))
  renderWithProviders(<OffImport />)
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Barcode or name'), '123')
  await user.click(screen.getByRole('button', { name: 'Find' }))
  expect(await screen.findByText('Is the label per 100 g or per 100 ml?')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Per 100 ml' }))
  await waitFor(() => expect(bases).toEqual([null, 'ml']))
})

it('accept_hidden_for_catalogue_product', async () => {
  detail(product('catalogue'))
  await screen.findByRole('heading', { name: 'Soup' })
  expect(screen.queryByRole('button', { name: 'Use them' })).not.toBeInTheDocument()
})

it('reconfirm_button_calls_api', async () => {
  let called = false
  server.use(http.post('*/overrides/11/reconfirm', () => {
    called = true
    return HttpResponse.json({ override_id: 11, pinned_revision_id: 9 })
  }))
  detail()
  await userEvent.click(await screen.findByRole('button', { name: 'Keep my figure' }))
  await waitFor(() => expect(called).toBe(true))
})

it('known_zero_and_comma_values_are_sent_as_strings', async () => {
  let body: unknown
  server.use(http.post('*/products', async ({ request }) => {
    body = await request.json()
    return HttpResponse.json({ product_id: 7 }, { status: 201 })
  }))
  renderWithProviders(<NewProductForm />)
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Name'), 'Drink')
  await user.type(screen.getByLabelText('Salt per 100 g'), '0')
  await user.type(screen.getByLabelText('Sugars per 100 g'), '12,5')
  await user.click(screen.getByRole('button', { name: 'Create product' }))
  await waitFor(() => expect(body).toMatchObject({ values: { salt: { value: '0' }, sugars: { value: '12.5' } } }))
})

it('off_name_search_imports_selected_barcode', async () => {
  let imported = false
  server.use(
    http.get('*/off/search', ({ request }) => {
      expect(new URL(request.url).searchParams.get('q')).toBe('peach')
      return HttpResponse.json([{ code: '123', product_name: 'Peach drink', brands: 'Oasis' }, { product_name: 'No barcode' }])
    }),
    http.post('*/products/import-off/123', () => {
      imported = true
      return HttpResponse.json({ product_id: 7 })
    }),
  )
  renderWithProviders(<OffImport />)
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Barcode or name'), 'peach')
  await user.click(screen.getByRole('button', { name: 'Find' }))
  expect(await screen.findByText('Oasis')).toBeInTheDocument()
  expect(screen.queryByText('No barcode')).not.toBeInTheDocument()
  await user.click(await screen.findByRole('button', { name: 'Import Peach drink' }))
  await waitFor(() => expect(imported).toBe(true))
})

it('user_can_accept_pending_revision_and_create_override', async () => {
  let accepted = false
  let correction: unknown
  server.use(
    http.post('*/products/7/revisions/9/accept', () => {
      accepted = true
      return HttpResponse.json({ product_id: 7, revision_id: 9, status: 'adopted' })
    }),
    http.post('*/products/7/overrides', async ({ request }) => {
      correction = await request.json()
      return HttpResponse.json({ override_id: 12 }, { status: 201 })
    }),
  )
  detail()
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Use them' }))
  await waitFor(() => expect(accepted).toBe(true))
  await user.type(screen.getByLabelText('Corrected value per 100 g'), '0,5')
  await user.type(screen.getByLabelText('Reason'), 'Label correction')
  await user.click(screen.getByRole('button', { name: 'Save correction' }))
  await waitFor(() => expect(correction).toEqual({ nutrient: 'salt', value: { value: '0.5' }, reason: 'Label correction', retain_across_revisions: false }))
})

it('dish_can_update_cooking_additions_and_refresh_day_queries', async () => {
  let body: unknown
  server.use(http.put('*/products/7/cooking-additions', async ({ request }) => {
    body = await request.json()
    return HttpResponse.json({ product_id: 7, includes_cooking_additions: 'no' })
  }))
  const { queryClient } = detail()
  queryClient.setQueryData(['day', '2026-10-13'], {})
  const user = userEvent.setup()
  await user.click(within(await screen.findByRole('group', { name: 'Does this include cooking oil and salt?' })).getByRole('button', { name: 'No' }))
  await waitFor(() => expect(body).toEqual({ value: 'no' }))
  await waitFor(() => expect(queryClient.getQueryState(['day', '2026-10-13'])?.isInvalidated).toBe(true))
})

it('create_product_with_meal_and_day_params_returns_to_day_with_sheet_reopen_state', async () => {
  server.use(http.post('*/products', () => HttpResponse.json({ product_id: 7 }, { status: 201 })))
  renderWithProviders(
    <Routes>
      <Route path="/products/new" element={<NewProductForm />} />
      <Route path="/day/:day" element={<LocationProbe />} />
    </Routes>,
    { route: '/products/new?meal=7&day=2099-12-25' },
  )
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Name'), 'Soup')
  await user.click(screen.getByRole('button', { name: 'Create product' }))
  const probe = await screen.findByTestId('probe')
  expect(JSON.parse(probe.textContent ?? '{}')).toEqual({
    pathname: '/day/2099-12-25',
    state: { reopenMealId: 7, productId: 7 },
  })
})

it('create_product_without_params_keeps_the_old_behaviour', async () => {
  server.use(http.post('*/products', () => HttpResponse.json({ product_id: 7 }, { status: 201 })))
  renderWithProviders(
    <Routes>
      <Route path="/products/new" element={<NewProductForm />} />
      <Route path="/products/:id" element={<LocationProbe />} />
    </Routes>,
    { route: '/products/new' },
  )
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Name'), 'Soup')
  await user.click(screen.getByRole('button', { name: 'Create product' }))
  const probe = await screen.findByTestId('probe')
  expect(JSON.parse(probe.textContent ?? '{}')).toEqual({ pathname: '/products/7', state: null })
})

it('off_import_with_meal_and_day_params_returns_to_day_with_sheet_reopen_state', async () => {
  server.use(http.post('*/products/import-off/123', () => HttpResponse.json({ product_id: 9 })))
  renderWithProviders(
    <Routes>
      <Route path="/products/new" element={<OffImport />} />
      <Route path="/day/:day" element={<LocationProbe />} />
    </Routes>,
    { route: '/products/new?meal=3&day=2099-12-25' },
  )
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Barcode or name'), '123')
  await user.click(screen.getByRole('button', { name: 'Find' }))
  const probe = await screen.findByTestId('probe')
  expect(JSON.parse(probe.textContent ?? '{}')).toEqual({
    pathname: '/day/2099-12-25',
    state: { reopenMealId: 3, productId: 9 },
  })
})

const known = (lower: string, upper: string | null = lower, more = {}) => ({ known: true, lower, upper, qualifier: 'none' as const, source: 'ciqual' as const, verification: 'unverified' as const, ...more })

it('reads like a label: French order, unknowns in one line, the source once', async () => {
  const data = product('catalogue')
  Object.assign(data, { name: 'Lentille cuite', name_en: 'Lentil, cooked', kind: 'product', family: 'seed', group: 'pulses' })
  data.values = { salt: known('0', '0.5', { qualifier: 'less_than' }), sugars: known('0', null, { qualifier: 'trace' }), fat: known('0.6'),
    energy_kcal: known('127', '127', { source: 'manual', verification: 'user_verified' }), fibre: known('8.5') } as Product['values']
  detail(data)
  expect(await screen.findByRole('heading', { name: 'Lentil, cooked' })).toBeInTheDocument()
  expect(screen.getByText('Lentille cuite')).toBeInTheDocument()
  expect(document.querySelector('.food-mark circle')?.getAttribute('fill')).toMatch(/^url\(#food-seed-/)
  const rows = within(screen.getByRole('table', { name: 'Values per 100 g' })).getAllByRole('row').map((r) => r.textContent)
  expect(rows).toEqual(['Energy127 kcalyour own entry, checked by you', 'Fat0,6 g', 'of which sugarstraces', 'Fibre8,5 g', 'Salt< 0,5 g'])
  expect(screen.getByText('From Ciqual, the French food table, not checked.')).toBeInTheDocument()
  expect(screen.getByText('Not known: saturated fat, carbohydrate, protein, caffeine, alcohol, polyols, erythritol.')).toBeInTheDocument()
})

it('shows what a usual helping does to the day', async () => {
  const data = product('catalogue')
  data.portions = [{ label: '1 bowl', amount: '250', kind: 'portion' }]
  let asked: unknown
  server.use(http.post('*/days/:day/try', async ({ request }) => {
    asked = await request.json()
    return HttpResponse.json({ plate: { fill: '0', slices: [] }, goals: { ...emptyDay('2026-12-29').goals, lines: goalLines({ salt: { lower: '2.5', upper: '5' } }) } })
  }))
  detail(data)
  const goals = await screen.findByRole('region', { name: 'Goals' })
  expect(within(goals).getByRole('heading', { name: '1 bowl (250 g) on your day' })).toBeInTheDocument()
  expect(within(goals).getByText('2,5')).toBeInTheDocument()
  expect(asked).toEqual({ foods: [{ product_id: 7, amount: '250', unit: 'g', quantity_source: 'user_estimate' }] })
})

it('your corrections stay listed, with the ones to check first', async () => {
  detail()
  expect(await screen.findByText(/You set salt to “not known” before its source changed/)).toBeInTheDocument()
  expect(screen.getByText('13 October 2026, waiting for you')).toBeInTheDocument()
})
