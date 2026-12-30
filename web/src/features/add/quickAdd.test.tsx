import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import { emptyDay, goalLines, server } from '../../test/handlers'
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
  }), http.post('*/meals/7/foods', async ({ request }) => {
    const { foods } = await request.json() as { foods: Record<string, unknown>[] }
    sent.push(...foods.map((body) => ({ body, key: request.headers.get('Idempotency-Key') })))
    return HttpResponse.json({ items: foods.map((_, n) => ({ item_id: n + 1, nutrients: {} })) })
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
  await waitFor(() => expect(screen.getByRole('searchbox')).toHaveValue(''))
  expect(screen.getByRole('button', { name: 'Undo Turkey ham' })).toBeInTheDocument()
})

it('steps an amount up and down, which makes it a figure of your own', async () => {
  server.use(http.post('*/parse', () => HttpResponse.json([FOODS[0]])))
  const user = userEvent.setup()
  renderWithProviders(<AddPage mealId={7} day="2026-12-29" onClose={vi.fn()} />)
  await user.type(screen.getByRole('searchbox'), '2 oeufs')
  const amount = await screen.findByLabelText('Amount of Egg, raw')
  await user.click(screen.getByRole('button', { name: 'More Egg, raw' }))
  await user.click(screen.getByRole('button', { name: 'More Egg, raw' }))
  await user.click(screen.getByRole('button', { name: 'Less Egg, raw' }))
  expect(amount).toHaveValue('110')
  await user.clear(amount)
  await user.type(amount, '7,5')
  await user.click(screen.getByRole('button', { name: 'Less Egg, raw' }))
  expect(amount).toHaveValue('7,5') // never down to nothing: that is what removing is for
  await user.click(screen.getByRole('button', { name: 'Add it' }))
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]!.body).toEqual({ product_id: 1, unit: 'g', amount: '7.5', quantity_source: 'user_estimate' })
})

it('a sentence that was read stands alone, without a search list under it', async () => {
  server.use(
    http.post('*/parse', () => HttpResponse.json(FOODS)),
    http.get('*/search', () => HttpResponse.json([{ product_id: 9, name: 'Egg sandwich', brand: null, basis_unit: 'g', portions: [], kcal_per_100: '200' }])),
  )
  const user = userEvent.setup()
  renderWithProviders(<AddPage mealId={7} day="2026-12-29" onClose={vi.fn()} />)
  const box = screen.getByRole('searchbox')
  await user.type(box, '2 oeufs et jambon')
  await screen.findByRole('region', { name: 'Foods in your sentence' })
  await waitFor(() => expect(screen.queryByText('Egg sandwich')).not.toBeInTheDocument())
  expect(screen.queryByRole('tab')).not.toBeInTheDocument()
  await user.clear(box)
  expect(await screen.findByRole('tab', { name: 'Recent' })).toBeInTheDocument()
})

it('says which meal the foods go to, and what they bring', async () => {
  const day = { ...emptyDay('2026-12-29'), meals: [{ meal_id: 7, meal_type: 'lunch', skipped: false, items: [] }] }
  server.use(
    http.get('*/days/:day', () => HttpResponse.json(day)),
    http.post('*/parse', () => HttpResponse.json(FOODS)),
    http.post('*/days/:day/try', () => HttpResponse.json({ ...emptyDay('2026-12-29'), goals: { ...day.goals, lines: goalLines({ protein: { lower: '21', upper: '21' } }) } })),
  )
  const user = userEvent.setup()
  renderWithProviders(<AddPage mealId={7} day="2026-12-29" onClose={vi.fn()} />)
  await user.type(screen.getByRole('searchbox'), '2 oeufs et jambon')
  const panel = await screen.findByRole('region', { name: 'Foods in your sentence' })
  expect(await within(panel).findByText('Protein 0 → 21 g')).toBeInTheDocument()
  expect(within(panel).getByRole('button', { name: 'Add all 2 to lunch' })).toBeEnabled()
})

it('adds nothing when one food fails, and all of them on a retry', async () => {
  let fail = true
  server.use(
    http.post('*/parse', () => HttpResponse.json(FOODS)),
    http.post('*/meals/7/foods', async ({ request }) => {
      const { foods } = await request.json() as { foods: Record<string, unknown>[] }
      if (fail) return HttpResponse.json({ detail: 'try again' }, { status: 503 })
      sent.push(...foods.map((body) => ({ body, key: null })))
      return HttpResponse.json({ items: foods.map((_, n) => ({ item_id: n + 1, nutrients: {} })) })
    }),
  )
  const user = userEvent.setup()
  renderWithProviders(<AddPage mealId={7} day="2026-12-29" onClose={vi.fn()} />)
  await user.type(screen.getByRole('searchbox'), '2 oeufs, jambon')
  await user.click(await screen.findByRole('button', { name: 'Add all 2' }))
  expect(await screen.findByText('Nothing was added: try again')).toBeInTheDocument()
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
