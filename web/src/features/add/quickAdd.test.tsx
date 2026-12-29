import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { AddPage } from './AddPage'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const item = (product_id: number, name: string, amount: string, lower: string | null, upper: string | null) =>
  ({ product_id, name, unit: 'g', amount, lower, upper, quantity_source: 'user_estimate' })
const FOODS = [
  { text: '2 oeufs', sure: true, choices: [{ label: 'Oeuf', dish: null, items: [item(1, 'Egg, raw', '100', '80', '120')], rules: null }] },
  { text: 'jambon', sure: false, choices: [
    { label: 'Jambon', dish: null, items: [item(2, 'Ham', '40', null, null)], rules: { status: 'avoid', reasons: ['contains pork'], notes: [] } },
    { label: 'Jambon de dinde', dish: null, items: [item(3, 'Turkey ham', '40', null, null)], rules: { status: 'ok', reasons: [], notes: [] } },
  ] },
]
const sent: { body: Record<string, unknown>; key: string | null }[] = []
beforeEach(() => {
  sent.length = 0
  server.use(http.post('*/meals/7/items', async ({ request }) => {
    sent.push({ body: await request.json() as Record<string, unknown>, key: request.headers.get('Idempotency-Key') })
    return HttpResponse.json({ item_id: sent.length, nutrients: {} })
  }))
})

it('logs a typed meal in one go, with the corrections made', async () => {
  server.use(http.post('*/parse', () => HttpResponse.json(FOODS)))
  const user = userEvent.setup()
  renderWithProviders(<AddPage mealId={7} day="2026-12-29" onClose={vi.fn()} />)
  await user.type(screen.getByRole('searchbox'), '2 oeufs et jambon')
  const panel = await screen.findByRole('region', { name: 'Foods in your sentence' })
  expect(within(panel).getByText('80–120 g')).toBeInTheDocument()
  expect(within(panel).getByRole('note')).toHaveTextContent('Breaks your food rules: contains pork')
  await user.selectOptions(within(panel).getByLabelText('Food for jambon'), 'Jambon de dinde')
  const amount = within(panel).getByLabelText('Amount of Turkey ham')
  await user.clear(amount)
  await user.type(amount, '62,5')
  await user.click(within(panel).getByRole('button', { name: 'Add all 2' }))
  await waitFor(() => expect(sent).toHaveLength(2))
  expect(sent[0]!.body).toEqual({ product_id: 1, unit: 'g', amount: '100', lower: '80', upper: '120', quantity_source: 'user_estimate' })
  expect(sent[1]!.body).toEqual({ product_id: 3, unit: 'g', amount: '62.5', quantity_source: 'user_estimate' })
  expect(sent[0]!.key).not.toBe(sent[1]!.key)
  await waitFor(() => expect(screen.getByRole('searchbox')).toHaveValue(''))
  expect(screen.getByRole('button', { name: 'Undo Turkey ham' })).toBeInTheDocument()
})

it('sends only what is missing when one food failed', async () => {
  let fail = true
  server.use(
    http.post('*/parse', () => HttpResponse.json(FOODS)),
    http.post('*/meals/7/items', async ({ request }) => {
      const body = await request.json() as Record<string, unknown>
      if (body.product_id === 2 && fail) return HttpResponse.json({ detail: 'try again' }, { status: 503 })
      sent.push({ body, key: null })
      return HttpResponse.json({ item_id: sent.length, nutrients: {} })
    }),
  )
  const user = userEvent.setup()
  renderWithProviders(<AddPage mealId={7} day="2026-12-29" onClose={vi.fn()} />)
  await user.type(screen.getByRole('searchbox'), '2 oeufs, jambon')
  await user.click(await screen.findByRole('button', { name: 'Add all 2' }))
  expect(await screen.findByText('Added 1 of 2 ingredients: try again')).toBeInTheDocument()
  fail = false
  await user.click(screen.getByRole('button', { name: 'Add all 2' }))
  await waitFor(() => expect(sent.map((s) => s.body.product_id)).toEqual([1, 2]))
})

it('a single food name stays a plain search', async () => {
  server.use(http.post('*/parse', () => HttpResponse.json([FOODS[0]])))
  const user = userEvent.setup()
  renderWithProviders(<AddPage mealId={7} day="2026-12-29" onClose={vi.fn()} />)
  await user.type(screen.getByRole('searchbox'), 'riz basmati')
  expect(await screen.findByText(/No matches/)).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Foods in your sentence' })).not.toBeInTheDocument()
})

it('finds a product by its typed barcode and says if it breaks a rule', async () => {
  const asked: string[] = []
  server.use(
    http.post('*/scan/:code', ({ request }) => {
      const url = new URL(request.url)
      asked.push(url.pathname + url.search)
      return url.searchParams.get('basis')
        ? HttpResponse.json({ type: 'product', product_id: 9, name: 'Bonbons', brand: 'X', basis_unit: 'g', portions: [], kcal_per_100: '340' })
        : HttpResponse.json({ detail: 'needs basis', needs_basis: true }, { status: 409 })
    }),
    http.get('*/products/9', () => HttpResponse.json({ product_id: 9, rules: { status: 'unsure', reasons: ['contains gelatine or animal fat of unstated origin'], notes: [] } })),
  )
  const user = userEvent.setup()
  renderWithProviders(<AddPage mealId={7} day="2026-12-29" onClose={vi.fn()} />)
  await user.click(screen.getByRole('button', { name: 'Scan a barcode' }))
  expect(await screen.findByText(/No camera available here/)).toBeInTheDocument()
  await user.type(screen.getByLabelText('Barcode number'), '3017 6204 22003')
  await user.click(screen.getByRole('button', { name: 'Find' }))
  await user.click(await screen.findByRole('button', { name: 'Per 100 g' }))
  expect(await screen.findByText('Bonbons')).toBeInTheDocument()
  expect(await screen.findByRole('note')).toHaveTextContent("Can't be sure it fits your food rules: contains gelatine")
  expect(asked).toEqual(['/scan/3017620422003', '/scan/3017620422003?basis=g'])
})

it('says when a barcode is unknown', async () => {
  server.use(http.post('*/scan/:code', () => HttpResponse.json({ detail: 'not found' }, { status: 404 })))
  const user = userEvent.setup()
  renderWithProviders(<AddPage mealId={7} day="2026-12-29" onClose={vi.fn()} />)
  await user.click(screen.getByRole('button', { name: 'Scan a barcode' }))
  await user.type(screen.getByLabelText('Barcode number'), '3017620422003')
  await user.click(screen.getByRole('button', { name: 'Find' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('3017620422003 is not in Open Food Facts yet')
  await user.click(screen.getByRole('button', { name: 'Scan again' }))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})
