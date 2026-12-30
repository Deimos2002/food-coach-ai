import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { emptyDay, goalLines, handlers } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import type { SearchResult } from '../../lib/types'
import { _resetForTests, stats } from '../../lib/trial'
import { AddPage } from './AddPage'

const server = setupServer(...handlers)
// Cast works around msw's deep-partial option typing; behaviour is msw's strict mode.
beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())
beforeEach(() => {
  localStorage.clear()
  _resetForTests()
})

const DAY = '2026-10-13'
const MEAL = 7

const yogurt: SearchResult = {
  product_id: 11,
  name: 'Greek yogurt',
  brand: 'Fage',
  basis_unit: 'g',
  portions: [{ label: '1 pot', amount: '170', kind: 'label' }],
  kcal_per_100: '97',
}

type Captured = { body: Record<string, unknown>; key: string | null }

function serveSearch(results: SearchResult[] = [yogurt]) {
  server.use(http.get('*/search', () => HttpResponse.json(results)))
}

function captureAdds(respond?: (n: number) => Response) {
  const calls: Captured[] = []
  server.use(
    http.post(`*/meals/${MEAL}/items`, async ({ request }) => {
      calls.push({
        body: (await request.json()) as Record<string, unknown>,
        key: request.headers.get('Idempotency-Key'),
      })
      return respond ? respond(calls.length) : HttpResponse.json({ item_id: 100, nutrients: {} })
    }),
  )
  return calls
}

const renderSheet = () => renderWithProviders(<AddPage mealId={MEAL} day={DAY} onClose={() => {}} />)
/** The food is in once it can be taken out again. */
const isIn = (name: string) => screen.findByRole('button', { name: `Undo ${name}` }, { timeout: 3000 })

async function pickYogurt(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByRole('searchbox', { name: 'Search food' }), 'yog')
  await user.click(await screen.findByRole('button', { name: /^Greek yogurt/ }))
}

describe('AddPage', () => {
  it('double_tap_add_sends_one_request', async () => {
    serveSearch()
    const calls = captureAdds()
    const { queryClient } = renderSheet()
    const inv = vi.spyOn(queryClient, 'invalidateQueries')
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '150')
    await user.dblClick(screen.getByRole('button', { name: 'Add' }))
    await isIn('Greek yogurt')
    expect(calls).toHaveLength(1)
    expect(calls[0]?.body).toEqual({ product_id: 11, amount: '150', unit: 'g', quantity_source: 'user_estimate' })
    expect(inv).toHaveBeenCalledWith({ queryKey: ['day', DAY] })
    expect(inv).toHaveBeenCalledWith({ queryKey: ['recent'] })
    expect(stats().cold.n).toBe(1)
  })

  it('network_retry_reuses_key', async () => {
    serveSearch()
    const calls = captureAdds((n) =>
      n === 1 ? HttpResponse.error() : HttpResponse.json({ item_id: 100, nutrients: {} }),
    )
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '150')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await isIn('Greek yogurt')
    expect(calls).toHaveLength(2)
    expect(calls[0]?.key).toBeTruthy()
    expect(calls[1]?.key).toBe(calls[0]?.key)
  })

  it('new quantity after a failure gets a new key', async () => {
    serveSearch()
    const calls = captureAdds(() => HttpResponse.json({ detail: 'amount too large' }, { status: 422 }))
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '9000')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(await screen.findByText('amount too large')).toBeInTheDocument()
    await user.clear(screen.getByLabelText('Amount'))
    await user.type(screen.getByLabelText('Amount'), '90')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(calls).toHaveLength(2))
    expect(calls[1]?.key).not.toBe(calls[0]?.key)
  })

  it('comma_amount_sent_as_dot_string', async () => {
    serveSearch()
    const calls = captureAdds()
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    const amount = screen.getByLabelText('Amount')
    expect(amount).toHaveAttribute('inputmode', 'decimal')
    await user.type(amount, '12,5')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]?.body.amount).toBe('12.5')
  })

  it('portion_chip_sets_amount_and_source', async () => {
    serveSearch()
    const calls = captureAdds()
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.click(screen.getByRole('button', { name: '1 pot (170 g)' }))
    expect(screen.getByLabelText('Amount')).toHaveValue('170')
    expect(screen.getByLabelText('Source')).toHaveValue('label_portion')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]?.body).toMatchObject({ amount: '170', quantity_source: 'label_portion' })
  })

  it('estimate range sends lower and upper', async () => {
    serveSearch()
    const calls = captureAdds()
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '100')
    await user.click(screen.getByLabelText('Estimate range'))
    await user.type(screen.getByLabelText('Lower'), '80')
    await user.type(screen.getByLabelText('Upper'), '120,5')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]?.body).toMatchObject({ amount: '100', lower: '80', upper: '120.5' })
  })

  it('unknown_kcal_shows_question_mark', async () => {
    serveSearch([{ ...yogurt, kcal_per_100: null }])
    renderSheet()
    const user = userEvent.setup()
    await user.type(screen.getByRole('searchbox', { name: 'Search food' }), 'yog')
    expect(await screen.findByText('? kcal / 100 g')).toBeInTheDocument()
    expect(screen.queryByText(/^0 kcal/)).not.toBeInTheDocument()
  })

  it('shows kcal per 100 and a create-product link', async () => {
    serveSearch()
    renderSheet()
    const user = userEvent.setup()
    await user.type(screen.getByRole('searchbox', { name: 'Search food' }), 'yog')
    expect(await screen.findByText('97 kcal / 100 g')).toBeInTheDocument()
    expect(screen.getByText('Fage')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Not found? Create product' })).toHaveAttribute(
      'href',
      `/products/new?meal=${MEAL}&day=${DAY}`,
    )
  })

  it('retired_product_shows_successors', async () => {
    serveSearch()
    const calls = captureAdds((n) =>
      n === 1
        ? HttpResponse.json({ detail: 'product retired', successors: [21, 22] }, { status: 422 })
        : HttpResponse.json({ item_id: 100, nutrients: {} }),
    )
    server.use(
      http.get('*/products/21', () => HttpResponse.json({ detail: 'not found' }, { status: 404 })),
      http.get('*/products/22', () => HttpResponse.json({ detail: 'not found' }, { status: 404 })),
    )
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '150')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(await screen.findByText('This product was replaced')).toBeInTheDocument()
    const other = await screen.findByRole('button', { name: 'Use #22' })
    await waitFor(() => expect(other).toBeEnabled())
    await user.click(other)
    await user.selectOptions(screen.getByLabelText('Unit'), 'g')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await isIn('Product #22')
    expect(calls[1]?.body.product_id).toBe(22)
    expect(calls[1]?.key).not.toBe(calls[0]?.key)
  })

  it('switch_to_successor_resets_unit_to_basis_unit', async () => {
    serveSearch()
    captureAdds((n) =>
      n === 1
        ? HttpResponse.json({ detail: 'product retired', successors: [22] }, { status: 422 })
        : HttpResponse.json({ item_id: 100, nutrients: {} }),
    )
    server.use(
      http.get('*/products/22', () =>
        HttpResponse.json({
          product_id: 22,
          name: 'Skyr',
          brand: null,
          basis_unit: 'ml',
          kind: 'product',
          values: {},
          portions: [],
          revisions: [],
          pending_reviews: [],
          overrides: [],
        }),
      ),
    )
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '150')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    const successorBtn = await screen.findByRole('button', { name: 'Use Skyr' })
    await user.click(successorBtn)
    await waitFor(() => expect(screen.getByLabelText('Unit')).toHaveValue('ml'))
  })

  it('switch_to_successor_submits_the_successor_unit_from_a_portion_chip', async () => {
    serveSearch()
    const calls = captureAdds((n) =>
      n === 1
        ? HttpResponse.json({ detail: 'product retired', successors: [22] }, { status: 422 })
        : HttpResponse.json({ item_id: 100, nutrients: {} }),
    )
    server.use(
      http.get('*/products/22', () =>
        HttpResponse.json({
          product_id: 22,
          name: 'Skyr',
          brand: null,
          basis_unit: 'ml',
          kind: 'product',
          values: {},
          portions: [{ label: '1 glass', amount: '200', kind: 'label' }],
          revisions: [],
          pending_reviews: [],
          overrides: [],
        }),
      ),
    )
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '150')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    const successorBtn = await screen.findByRole('button', { name: 'Use Skyr' })
    await user.click(successorBtn)
    await waitFor(() => expect(screen.getByLabelText('Unit')).toHaveValue('ml'))
    await user.click(await screen.findByRole('button', { name: '1 glass (200 ml)' }))
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(calls).toHaveLength(2))
    expect(calls[1]?.body).toMatchObject({ product_id: 22, amount: '200', unit: 'ml' })
  })

  it('successor_button_shows_name_with_fallback_on_error', async () => {
    serveSearch()
    captureAdds(() => HttpResponse.json({ detail: 'product retired', successors: [21, 22] }, { status: 422 }))
    server.use(
      http.get('*/products/21', () =>
        HttpResponse.json({
          product_id: 21,
          name: 'Oat drink',
          brand: null,
          basis_unit: 'ml',
          kind: 'product',
          values: {},
          portions: [],
          revisions: [],
          pending_reviews: [],
          overrides: [],
        }),
      ),
      http.get('*/products/22', () => HttpResponse.json({ detail: 'not found' }, { status: 404 })),
    )
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '150')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(await screen.findByRole('button', { name: 'Use Oat drink' })).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Use #22' })).toBeInTheDocument()
  })

  it('change_button_disabled_while_submit_busy', async () => {
    serveSearch()
    const deferred: { resolve: () => void } = { resolve: () => {} }
    server.use(
      http.post(`*/meals/${MEAL}/items`, async () => {
        await new Promise<void>((resolve) => {
          deferred.resolve = resolve
        })
        return HttpResponse.json({ item_id: 100, nutrients: {} })
      }),
    )
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '150')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Change' })).toBeDisabled())
    deferred.resolve()
  })

  it('converts_all_commas_in_amount', async () => {
    serveSearch()
    const calls = captureAdds()
    renderSheet()
    const user = userEvent.setup()
    await pickYogurt(user)
    await user.type(screen.getByLabelText('Amount'), '1,2,3')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]?.body.amount).toBe('1.2.3')
  })

  it('short_query_shows_recent_items', async () => {
    let searched = false
    server.use(
      http.get('*/recent-items', () =>
        HttpResponse.json([
          {
            product_id: 5,
            name: 'Oats',
            brand: null,
            basis_unit: 'g',
            last_amount: '40',
            last_unit: 'g',
            last_logged_at: '2026-10-12T08:00:00Z',
          },
        ]),
      ),
      http.get('*/search', () => {
        searched = true
        return HttpResponse.json([])
      }),
    )
    renderSheet()
    const user = userEvent.setup()
    expect(await screen.findByRole('button', { name: /^Oats/ })).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox', { name: 'Search food' }), 'o')
    await new Promise((r) => setTimeout(r, 300))
    expect(searched).toBe(false)
    expect(screen.getByRole('button', { name: /^Oats/ })).toBeInTheDocument()
  })
})


it('search autofocuses and shows badges; tabs filter Dishes and Fast food', async () => {
  server.use(http.get('*/search', () => HttpResponse.json([
    yogurt,
    { ...yogurt, product_id: 12, name: 'Apple', brand: null },
    { type: 'meal', template_id: 9, name: 'Burger', name_en: null, chain: 'Grill', estimate: true },
    { type: 'meal', template_id: 10, name: 'Soup', name_en: null, chain: null, estimate: false },
  ])))
  renderSheet()
  const user = userEvent.setup()
  expect(screen.getByRole('searchbox')).toHaveFocus()
  await user.type(screen.getByRole('searchbox'), 'food')
  expect(await screen.findByText('Grill')).toBeInTheDocument()
  expect(screen.getByText('Estimate')).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: 'Dishes' }))
  expect(screen.queryByText('Apple')).not.toBeInTheDocument()
  expect(screen.getByText('Soup')).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: 'Fast food' }))
  expect(screen.getByText('Greek yogurt')).toBeInTheDocument()
  expect(screen.queryByText('Soup')).not.toBeInTheDocument()
})
it('portion chip then plus adds that amount; added tray totals and undo deletes the item', async () => {
  serveSearch()
  const calls = captureAdds(() => HttpResponse.json({ item_id: 100, nutrients: { energy_kcal: { known: true, lower: '165', upper: '165', qualifier: 'none' } } }))
  const deleted = vi.fn()
  server.use(http.delete('*/meal-items/100', () => { deleted(); return new HttpResponse(null, { status: 204 }) }))
  renderSheet()
  const user = userEvent.setup()
  await user.type(screen.getByRole('searchbox'), 'yog')
  await user.click(await screen.findByRole('button', { name: '1 pot (170 g)' }))
  await user.click(screen.getByRole('button', { name: 'Add 170 g of Greek yogurt' }))
  expect(await screen.findByLabelText('Added total')).toHaveTextContent('165 kcal')
  expect(calls[0]?.body).toMatchObject({ amount: '170', quantity_source: 'label_portion' })
  await user.click(screen.getByRole('button', { name: 'Undo Greek yogurt' }))
  await waitFor(() => expect(deleted).toHaveBeenCalledOnce())
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Undo Greek yogurt' })).not.toBeInTheDocument())
})
it('done returns to the same day with items saved', async () => {
  serveSearch(); const calls = captureAdds()
  const close = vi.fn()
  renderWithProviders(<AddPage mealId={MEAL} day={DAY} onClose={close} />)
  const user = userEvent.setup()
  await pickYogurt(user)
  await user.type(screen.getByLabelText('Amount'), '150')
  await user.click(screen.getByRole('button', { name: 'Add' }))
  expect(await screen.findByRole('button', { name: 'Undo Greek yogurt' })).toBeInTheDocument()
  expect(close).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Done' }))
  expect(close).toHaveBeenCalledOnce(); expect(calls).toHaveLength(1)
})

it('failed quick add keeps the same key and portion on retry', async () => {
  serveSearch()
  const calls = captureAdds((n) => n === 1 ? HttpResponse.json({ detail: 'try again' }, { status: 422 }) : HttpResponse.json({ item_id: 100, nutrients: {} }))
  renderSheet(); const user = userEvent.setup()
  await user.type(screen.getByRole('searchbox'), 'yog')
  await user.click(await screen.findByRole('button', { name: '1 pot (170 g)' }))
  await user.click(screen.getByRole('button', { name: 'Add 170 g of Greek yogurt' }))
  expect(await screen.findByText('try again')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Add' }))
  await waitFor(() => expect(calls).toHaveLength(2))
  expect(calls[1]?.key).toBe(calls[0]?.key)
  expect(calls[1]?.body).toEqual(calls[0]?.body)
})
it('a dish goes in whole or not at all, and a retry sends the same key', async () => {
  server.use(http.get('*/search', () => HttpResponse.json([{ type: 'meal', template_id: 9, name: 'Soup', name_en: null, chain: null, estimate: true }])),
    http.get('*/meal-templates/9', () => HttpResponse.json({ id: 9, name: 'Soup', name_en: null, chain: null, estimate: true, totals: {}, items: [{ product_id: 1, name: 'Carrot', name_en: null, grams: '80', nutrients: {} }, { product_id: 2, name: 'Beans', name_en: null, grams: '90', nutrients: {} }] })))
  const keys: (string | null)[] = []
  server.use(http.post(`*/meals/${MEAL}/foods`, ({ request }) => {
    keys.push(request.headers.get('Idempotency-Key'))
    return keys.length === 1 ? HttpResponse.json({ detail: 'failed' }, { status: 503 })
      : HttpResponse.json({ items: [{ item_id: 1, nutrients: {} }, { item_id: 2, nutrients: {} }] }, { status: 201 })
  }))
  renderSheet(); const user = userEvent.setup()
  await user.type(screen.getByRole('searchbox'), 'soup')
  await user.click(await screen.findByRole('button', { name: /Soup/ }))
  await user.click(await screen.findByRole('button', { name: 'Add' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Nothing was added: failed')
  expect(screen.queryByRole('button', { name: /^Undo/ })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Add' }))
  expect(await screen.findByRole('button', { name: 'Undo Soup: Beans' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Undo Soup: Carrot' })).toBeInTheDocument()
  expect(keys[1]).toBe(keys[0])
})

it('a food that breaks a rule says so before the plus, which says how much it adds', async () => {
  const milk = { ...yogurt, product_id: 1, name: 'Lait demi-écrémé', brand: 'Lactel', portions: [], barcode: '3250391234567',
    rules: { status: 'avoid' as const, reasons: ['contains milk'], notes: [] } }
  serveSearch([milk, { ...milk, product_id: 2, barcode: '3250391230001' }, { ...yogurt, rules: { status: 'unsure', reasons: ['no ingredients list to check'], notes: [] } }])
  const calls = captureAdds()
  renderSheet(); const user = userEvent.setup()
  await user.type(screen.getByRole('searchbox'), 'lait')
  const [first, twin, other] = await within(await screen.findByRole('list', { name: 'Search results' })).findAllByRole('listitem')
  expect(first).toHaveTextContent('Breaks your food rules: contains milk')
  expect(first).toHaveTextContent('barcode …4567')
  expect(twin).toHaveTextContent('barcode …0001')
  expect(other).toHaveTextContent('Not sure it fits your food rules')
  expect(other).not.toHaveTextContent('barcode')
  // It stays possible to record what was eaten, with the amount in plain sight and a way back.
  await user.click(within(first!).getByRole('button', { name: 'Add 100 g of Lait demi-écrémé' }))
  expect(await screen.findByText('Added Lait demi-écrémé, 100 g')).toBeInTheDocument()
  expect(calls[0]?.body.amount).toBe('100')
})

it('Saved shows saved meals and Recent returns to recent items', async () => {
  server.use(http.get('*/saved-meals', () => HttpResponse.json([{ id: 8, name: 'Evening bowl', items: [] }])), http.get('*/recent-items', () => HttpResponse.json([{ product_id: 5, name: 'Oats', brand: null, basis_unit: 'g', last_amount: '40', last_unit: 'g' }])))
  renderSheet(); const user = userEvent.setup()
  expect(await screen.findByRole('button', { name: /^Oats/ })).toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: 'Saved' }))
  expect(await screen.findByRole('button', { name: 'Evening bowl' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Oats/ })).not.toBeInTheDocument()
  await user.click(screen.getByRole('tab', { name: 'Recent' }))
  expect(await screen.findByRole('button', { name: /^Oats/ })).toBeInTheDocument()
})

it('saved additions remain undoable if refreshing their details fails', async () => {
  server.use(http.get('*/saved-meals', () => HttpResponse.json([{ id: 8, name: 'Evening bowl', items: [] }])),
    http.post('*/saved-meals/8/use', () => HttpResponse.json({ added: [81], blocked: [] })),
    http.get(`*/days/${DAY}`, () => HttpResponse.json({ detail: 'offline' }, { status: 503 })))
  renderSheet(); const user = userEvent.setup()
  await user.click(screen.getByRole('tab', { name: 'Saved' }))
  await user.click(await screen.findByRole('button', { name: 'Evening bowl' }))
  expect(await screen.findByRole('button', { name: 'Undo Saved meal ingredient' })).toBeInTheDocument()
  expect(screen.getByLabelText('Added total')).toHaveTextContent('?')
})

it('saved retry reuses its action key; intentional re-add starts a new action', async () => {
  const keys: (string | null)[] = []
  let fail = true
  server.use(http.get('*/saved-meals', () => HttpResponse.json([{ id: 8, name: 'Bowl', items: [] }])), http.post('*/saved-meals/8/use', async ({ request }) => {
    keys.push(request.headers.get('Idempotency-Key'))
    await new Promise((resolve) => setTimeout(resolve, 50))
    return fail ? HttpResponse.error() : HttpResponse.json({ added: [81], blocked: [] })
  }))
  renderSheet(); const user = userEvent.setup()
  await user.click(screen.getByRole('tab', { name: 'Saved' }))
  await user.dblClick(await screen.findByRole('button', { name: 'Bowl' }))
  await screen.findByRole('alert')
  expect(keys).toHaveLength(1)
  fail = false
  await user.click(screen.getByRole('button', { name: 'Bowl' }))
  await screen.findByRole('button', { name: 'Undo Saved meal ingredient' })
  expect(keys[1]).toBe(keys[0])
  await waitFor(() => expect(screen.getByRole('button', { name: 'Bowl' })).toBeEnabled())
  await user.click(screen.getByRole('button', { name: 'Bowl' }))
  await waitFor(() => expect(keys).toHaveLength(3))
  expect(keys[2]).not.toBe(keys[1])
})
it('saved partial blocked retry does not repeat successful ingredients in tray', async () => {
  const keys: (string | null)[] = []
  server.use(http.get('*/saved-meals', () => HttpResponse.json([{ id: 8, name: 'Bowl', items: [] }])), http.post('*/saved-meals/8/use', ({ request }) => {
    keys.push(request.headers.get('Idempotency-Key'))
    return HttpResponse.json({ added: [81], blocked: [{ product_id: 2, reason: 'retired', successors: [3] }] })
  }))
  renderSheet(); const user = userEvent.setup()
  await user.click(screen.getByRole('tab', { name: 'Saved' }))
  await user.click(await screen.findByRole('button', { name: 'Bowl' }))
  await screen.findByRole('alert')
  await user.click(screen.getByRole('button', { name: 'Bowl' }))
  await waitFor(() => expect(keys).toHaveLength(2))
  expect(keys[1]).toBe(keys[0])
  expect(screen.getAllByRole('button', { name: 'Undo Saved meal ingredient' })).toHaveLength(1)
})

it('named 100 g portion and default grams chip have exclusive selected states', async () => {
  serveSearch([{ ...yogurt, portions: [{ label: 'Small pot', amount: '100', kind: 'label' }] }])
  renderSheet(); const user = userEvent.setup()
  await user.type(screen.getByRole('searchbox'), 'yog')
  const named = await screen.findByRole('button', { name: 'Small pot (100 g)' })
  const grams = screen.getByRole('button', { name: '100 g' })
  await user.click(named)
  expect(named).toHaveAttribute('aria-pressed', 'true')
  expect(grams).toHaveAttribute('aria-pressed', 'false')
  await user.click(grams)
  expect(grams).toHaveAttribute('aria-pressed', 'true')
  expect(named).toHaveAttribute('aria-pressed', 'false')
})

const OATS = { product_id: 5, name: 'Flocons d\'avoine', name_en: 'Oats', brand: null, basis_unit: 'g', last_amount: '40.5', last_unit: 'g', family: 'seed', group: 'whole_grain' }
const slice = (name: string, over = {}) => ({ name, family: 'seed', group: 'whole_grain', lower: '40', upper: '40', share: '1', foods: 1, fresh: false, ...over })

it('a recent food goes in again with one tap, and the list stays where it was', async () => {
  server.use(http.get('*/recent-items', () => HttpResponse.json([OATS])))
  const calls = captureAdds()
  renderSheet(); const user = userEvent.setup()
  const row = (await screen.findByRole('button', { name: /^Oats/ })).closest('li')!
  expect(row).toHaveTextContent('40,5 g')
  expect(row.querySelector('.food-mark circle')?.getAttribute('fill')).toMatch(/^url\(#food-seed-/)
  await user.click(within(row).getByRole('button', { name: /^Add .* of Oats again$/ }))
  await isIn('Oats')
  expect(calls[0]?.body).toEqual({ product_id: 5, amount: '40.5', unit: 'g', quantity_source: 'user_estimate' })
  expect(row).toBeInTheDocument()
  expect(within(screen.getByRole('status')).getByRole('button', { name: 'Undo' })).toBeInTheDocument()
  // Tapping again is a second helping, not a retry.
  await user.click(within(row).getByRole('button', { name: /^Add .* of Oats again$/ }))
  await waitFor(() => expect(calls).toHaveLength(2))
  expect(calls[1]?.key).not.toBe(calls[0]?.key)
})

it('going back from a food returns to the same results', async () => {
  serveSearch(); renderSheet(); const user = userEvent.setup()
  await pickYogurt(user)
  await user.click(screen.getByRole('button', { name: 'Change' }))
  expect(screen.getByRole('searchbox')).toHaveValue('yog')
  expect(screen.getByRole('button', { name: /^Greek yogurt/ })).toBeInTheDocument()
})

it('shows the day filling up: its plate, its energy and its goals after each food', async () => {
  let eaten = false
  server.use(
    http.get('*/recent-items', () => HttpResponse.json([OATS])),
    http.post('*/meals/7/items', () => { eaten = true; return HttpResponse.json({ item_id: 100, nutrients: {} }) }),
    http.get('*/days/:day', () => HttpResponse.json({
      ...emptyDay(DAY),
      ...(eaten ? { plate: { fill: '0.4', slices: [slice('Oats')] }, goals: { energy: { eaten: '150', target: '2170', left: '2020', sure: true }, lines: goalLines({ fibre: { lower: '4', upper: '4' } }) } } : {}),
    })),
  )
  renderSheet(); const user = userEvent.setup()
  expect(await screen.findByRole('img', { name: 'An empty plate' })).toBeInTheDocument()
  await user.click(await screen.findByRole('button', { name: /^Add .* of Oats again$/ }))
  expect(await screen.findByRole('img', { name: 'Your plate by weight: Oats, 40 g' })).toBeInTheDocument()
  expect(screen.getByText('About 150')).toBeInTheDocument()
  expect(within(screen.getByRole('region', { name: 'Goals' })).getByText(/of 30 g/)).toHaveTextContent('4 of 30 g')
})

it('tries an amount on the day before it is added', async () => {
  serveSearch()
  const asked: unknown[] = []
  server.use(http.post('*/days/:day/try', async ({ request }) => {
    asked.push(await request.json())
    return HttpResponse.json({ plate: { fill: '0.4', slices: [slice('Yogurt', { fresh: true })] }, goals: { ...emptyDay(DAY).goals, lines: goalLines({ protein: { lower: '17', upper: '17' } }) } })
  }))
  renderSheet(); const user = userEvent.setup()
  await pickYogurt(user)
  await user.click(screen.getByRole('button', { name: '1 pot (170 g)' }))
  expect(await screen.findByText('Protein 0 → 17 g')).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Your plate by weight: Yogurt, 40 g, being tried' })).toBeInTheDocument()
  expect(asked).toEqual([{ foods: [{ product_id: 11, amount: '170', unit: 'g', quantity_source: 'label_portion' }] }])
  await user.click(screen.getByRole('button', { name: 'Change' }))
  expect(await screen.findByRole('img', { name: 'An empty plate' })).toBeInTheDocument()
})

it('a food replaced since the meal was saved is chosen again, with its amount', async () => {
  const calls = captureAdds()
  let used = 0
  server.use(
    http.get('*/saved-meals', () => HttpResponse.json([{ id: 3, name: 'Lunch combo', items: [{ product_id: 5, name: 'Rice', amount: '100', unit: 'g' }] }])),
    http.post('*/saved-meals/3/use', () => { used++; return HttpResponse.json({ added: [101], blocked: [{ product_id: 5, reason: 'retired', successors: [21, 22] }] }) }),
    http.get('*/products/22', () => HttpResponse.json({ product_id: 22, name: 'Basmati rice', basis_unit: 'g', portions: [], values: {} })),
  )
  renderWithProviders(<AddPage mealId={MEAL} day={DAY} tab="Saved" onClose={() => {}} />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Lunch combo Rice' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Rice was replaced')
  await user.click(await screen.findByRole('button', { name: 'Use Basmati rice' }))
  // Nothing goes in on its own.
  expect(screen.getByLabelText('Amount')).toHaveValue('100')
  expect(screen.getByLabelText('Unit')).toHaveValue('g')
  expect(calls).toHaveLength(0)
  await user.click(screen.getByRole('button', { name: 'Add' }))
  await isIn('Basmati rice')
  expect(calls[0]?.body).toMatchObject({ product_id: 22, amount: '100', unit: 'g', quantity_source: 'user_estimate' })
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(used).toBe(1)
})

it('a portion that already says its weight does not say it twice', async () => {
  server.use(http.get('*/products/5', () => HttpResponse.json({ product_id: 5, name: 'Yaourt', basis_unit: 'g', values: {}, portions: [{ label: '1 pot (170 g)', amount: '170', kind: 'portion' }, { label: '1 bowl', amount: '250', kind: 'portion' }] })))
  renderWithProviders(<AddPage mealId={MEAL} day={DAY} onClose={() => {}} initialProduct={{ product_id: 5, name: 'Yogurt', basis_unit: 'g', portions: [] }} />)
  expect(await screen.findByRole('button', { name: '1 pot (170 g)' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: '1 bowl (250 g)' })).toBeInTheDocument()
})
