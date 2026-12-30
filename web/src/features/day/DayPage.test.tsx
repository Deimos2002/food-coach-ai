import { AddPage } from '../add/AddPage'
import type { PickedProduct } from '../add/food'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, useLocation, Route, Routes } from 'react-router-dom'
import { emptyDay, emptyPicture, goalLines, handlers } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { setTokenProvider } from '../../lib/auth'
import { localDay } from '../../lib/dates'
import type { DayView, MealIdea, PlateSlice, Product } from '../../lib/types'
import { DayPage } from './DayPage'

const server = setupServer(...handlers)
// Cast works around msw's deep-partial option typing; behaviour is msw's strict mode.
beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const DAY = '2026-10-13'

function renderDay(onAdd = vi.fn()) {
  renderWithProviders(
    <Routes>
      <Route path="/day/:day" element={<DayPage onAdd={onAdd} />} />
    </Routes>,
    { route: `/day/${DAY}` },
  )
  return onAdd
}

function loggedDay(): DayView {
  const d = emptyDay(DAY)
  d.status = 'partial'
  d.meals = [
    {
      meal_id: 7,
      meal_type: 'breakfast',
      skipped: false,
      items: [
        {
          item_id: 1,
          name: 'Oats',
          requested_product_id: 1,
          resolved_product_id: 1,
          profile_revision_id: 1,
          quantity: { kind: 'recorded', value: '40', lower: null, upper: null, unit: 'g', source: 'weighed' },
          nutrients: { energy_kcal: { known: true, lower: '150', upper: '150', qualifier: 'none' } },
          logged_at: '2026-10-13T08:00:00Z',
          consumed_at: null,
        },
      ],
    },
  ]
  return d
}

describe('DayPage', () => {
  it('shows meals, items and status', async () => {
    server.use(http.get('*/days/:day', () => HttpResponse.json(loggedDay())))
    renderDay()
    expect(await screen.findByText('Oats')).toBeInTheDocument()
    expect(screen.getByText('40 g')).toBeInTheDocument()
    expect(screen.getByLabelText('Meal energy')).toHaveTextContent('150 kcal')
    expect(screen.getByText('Partial')).toBeInTheDocument()
    for (const m of ['Breakfast', 'Lunch', 'Dinner', 'Snack']) {
      expect(screen.getByRole('heading', { name: m })).toBeInTheDocument()
    }
  })

  it('never_says_you_ate', async () => {
    server.use(http.get('*/days/:day', () => HttpResponse.json(loggedDay())))
    renderDay()
    await screen.findByText('Oats')
    expect(document.body.textContent ?? '').not.toMatch(/you ate/i)
  })

  it('mark_day_complete_calls_api', async () => {
    let body: unknown = null
    let complete = false
    server.use(
      http.get('*/days/:day', () => {
        const d = loggedDay()
        if (complete) d.status = 'complete'
        return HttpResponse.json(d)
      }),
      http.put('*/days/:day/status', async ({ request }) => {
        body = await request.json()
        complete = true
        return HttpResponse.json({ day: DAY, status: 'complete' })
      }),
    )
    renderDay()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Mark day complete' }))
    await waitFor(() => expect(body).toEqual({ status: 'complete' }))
    expect(await screen.findByRole('button', { name: 'Reopen' })).toBeInTheDocument()
    expect(screen.getByText('Complete ✓')).toBeInTheDocument()
  })

  it('add_on_missing_meal_creates_meal_then_calls_onAdd', async () => {
    let body: unknown = null
    server.use(
      http.post('*/meals', async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ meal_id: 42 })
      }),
    )
    const onAdd = renderDay()
    const user = userEvent.setup()
    const lunch = await screen.findByTestId('meal-lunch')
    await user.click(within(lunch).getByRole('button', { name: 'Add to Lunch' }))
    await waitFor(() => expect(onAdd).toHaveBeenCalledWith(42))
    expect(body).toEqual({ day: DAY, meal_type: 'lunch' })
  })

  it('mark skipped calls setSkipped', async () => {
    let body: unknown = null
    server.use(
      http.get('*/days/:day', () => HttpResponse.json({ ...loggedDay(), meals: [{ meal_id: 7, meal_type: 'breakfast', skipped: false, items: [] }] })),
      http.put('*/meals/7/skipped', async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ meal_id: 7, skipped: true })
      }),
    )
    renderDay()
    const user = userEvent.setup()
    await user.click(within(await screen.findByTestId('meal-breakfast')).getByRole('button', { name: 'Meal options' }))
    await user.click(within(screen.getByTestId('meal-breakfast')).getByRole('button', { name: 'Mark skipped' }))
    await waitFor(() => expect(body).toEqual({ skipped: true }))
  })

  it('tapping an item opens the edit dialog', async () => {
    server.use(http.get('*/days/:day', () => HttpResponse.json(loggedDay())))
    renderDay()
    const user = userEvent.setup()
    await screen.findByText('Oats')
    await user.click(within(screen.getByTestId('meal-breakfast')).getByRole('button', { name: /Oats/ }))
    expect(await screen.findByRole('dialog', { name: 'Edit item' })).toBeInTheDocument()
  })

  it('the last food added can be corrected from the top, and the meals are one tap away', async () => {
    const day = loggedDay()
    day.meals[0]!.items.push({ ...day.meals[0]!.items[0]!, item_id: 2, name: 'Pear, raw', logged_at: '2026-10-13T09:00:00Z' })
    server.use(http.get('*/days/:day', () => HttpResponse.json(day)))
    renderDay()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'All meals, finish the day' }))
    expect(screen.getByRole('heading', { name: 'Meals' })).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Last added: Pear, 40 g. Edit' }))
    expect(await screen.findByRole('heading', { name: 'Edit Pear, raw' })).toBeInTheDocument()
  })

  it('a day without food cannot be marked complete', async () => {
    renderDay()
    expect(await screen.findByRole('button', { name: 'Mark day complete' })).toBeDisabled()
    expect(screen.getByText('Add what you ate first.')).toBeInTheDocument()
  })

  it('reopens the add-item sheet pre-selected on the new product after returning from create', async () => {
    server.use(
      http.get('*/days/:day', () => HttpResponse.json(loggedDay())),
      http.get('*/products/55', () =>
        HttpResponse.json({
          product_id: 55,
          owner: 'user',
          name: 'Homemade bread',
          brand: null,
          basis_unit: 'g',
          kind: 'product',
          includes_cooking_additions: null,
          values: {} as Product['values'],
          portions: [],
          revisions: [],
          pending_reviews: [],
          overrides: [],
        } satisfies Product),
      ),
    )
    setTokenProvider({ getToken: async () => 'test-token' })
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter
          initialEntries={[{ pathname: `/day/${DAY}`, state: { reopenMealId: 7, productId: 55 } }]}
        >
          <Routes>
            <Route path="/day/:day" element={<DayPage />} />
            <Route path="/add/:day/:meal" element={<ReturnedAdd />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )
    expect(await screen.findByRole('main', { name: 'Add food' })).toBeInTheDocument()
    expect(await screen.findByText('Homemade bread')).toBeInTheDocument()
  })

  it('prev and next move one day', async () => {
    renderDay()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Previous day' }))
    expect(await screen.findByRole('button', { name: 'Choose date 2026-10-12' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next day' }))
    await user.click(screen.getByRole('button', { name: 'Next day' }))
    expect(await screen.findByRole('button', { name: 'Choose date 2026-10-14' })).toBeInTheDocument()
  })

  it('rolls over to the new local day at midnight when viewing "/"', async () => {
    try {
      vi.useFakeTimers()
      vi.setSystemTime(new Date(2026, 9, 13, 23, 59, 0))
      renderWithProviders(
        <Routes>
          <Route path="/" element={<DayPage onAdd={vi.fn()} />} />
        </Routes>,
        { route: '/' },
      )
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0)
      })
      expect(screen.getByRole('button', { name: 'Choose date 2026-10-13' })).toBeInTheDocument()
      await act(async () => {
        await vi.advanceTimersByTimeAsync(2 * 60 * 1000)
      })
      expect(screen.getByRole('button', { name: 'Choose date 2026-10-14' })).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('does not act on a stale meal id when the day rolled over before the click', async () => {
    try {
      const onAdd = vi.fn()
      vi.useFakeTimers()
      vi.setSystemTime(new Date(2026, 9, 13, 12, 0, 0))
      server.use(http.get('*/days/:day', () => HttpResponse.json(loggedDay())))
      renderWithProviders(
        <Routes>
          <Route path="/" element={<DayPage onAdd={onAdd} />} />
        </Routes>,
        { route: '/' },
      )
      await act(async () => {
        await vi.advanceTimersByTimeAsync(50)
      })
      expect(screen.getByRole('button', { name: 'Choose date 2026-10-13' })).toBeInTheDocument()
      expect(screen.getByTestId('meal-breakfast')).toBeInTheDocument()
      // Clock skips to the next day without the scheduled midnight timer having fired yet,
      // simulating the moment right after midnight before the tab has re-rendered.
      vi.setSystemTime(new Date(2026, 9, 14, 0, 0, 5))
      fireEvent.click(within(screen.getByTestId('meal-breakfast')).getByRole('button', { name: 'Add to Breakfast' }))
      expect(onAdd).not.toHaveBeenCalled()
      expect(screen.getByRole('button', { name: 'Choose date 2026-10-14' })).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })
})

it('Today opens full-page Add after creating a missing meal', async () => {
  server.use(http.post('*/meals', () => HttpResponse.json({ meal_id: 42 })))
  renderWithProviders(<Routes><Route path="/day/:day" element={<DayPage />} /><Route path="/add/:day/:meal" element={<h1>Add for 2026-10-13 meal 42</h1>} /></Routes>, { route: `/day/${DAY}` })
  await userEvent.setup().click(within(await screen.findByTestId('meal-lunch')).getByRole('button', { name: 'Add to Lunch' }))
  expect(await screen.findByRole('heading', { name: 'Add for 2026-10-13 meal 42' })).toBeInTheDocument()
})

function ReturnedAdd() {
  const location = useLocation()
  const state = location.state as { initialProduct: PickedProduct }
  return <AddPage mealId={7} day={DAY} initialProduct={state.initialProduct} onClose={() => {}} />
}

const slice = (name: string, share: string, fresh = false): PlateSlice =>
  ({ name, family: 'veg', group: 'fruit_veg', lower: '150', upper: '150', share, foods: 1, fresh })

/** A day at 355 g of fruit and veg, and a dinner that would bring it to 505. */
function withIdea(): { day: DayView; idea: MealIdea } {
  const day = { ...loggedDay(), day: localDay() }
  day.plate = { fill: '0.5', slices: [slice('Apple', '1')] }
  day.goals = {
    energy: { eaten: '1580', target: '2170', left: '590', sure: true },
    lines: goalLines({ fruit_veg: { lower: '355', upper: '355', left: '45' }, fibre: { status: 'met', lower: '35', upper: '35', left: '0' }, protein: { status: 'met', lower: '146', upper: '146', left: '0' } }),
  }
  return { day, idea: {
    template_id: 5, name: 'Salmon and lentils', scale: '1.25', kcal: '590',
    reasons: ['Fish: makes 2 of 2 this week.'], cautions: ['Its salt is not fully known.'], notes: ['choose halal meat'],
    plate: { fill: '0.8', slices: [slice('Apple', '0.5'), slice('Lentil', '0.5', true)] },
    goals: { energy: { eaten: '2170', target: '2170', left: '0', sure: true }, lines: day.goals.lines.map((x) => (x.key === 'fruit_veg' ? { ...x, lower: '505', upper: '505', left: '0', status: 'met' as const } : x)) },
  } }
}

const dinnerDish = {
  id: 5, name: 'Saumon', name_en: 'Salmon and lentils', cuisine: 'Everyday', chain: null, estimate: true, source_url: null, totals: {},
  items: [{ product_id: 1, name: 'Saumon', name_en: 'Salmon', grams: '130', nutrients: {} }, { product_id: 2, name: 'Lentilles', name_en: 'Lentils', grams: '150', nutrients: {} }],
  rules: { status: 'ok', reasons: [], notes: ['choose halal meat'] },
}

function renderToday(hour = 19) {
  return renderWithProviders(<Routes><Route path="/" element={<DayPage hour={hour} />} /><Route path="/day/:day" element={<DayPage />} /></Routes>, { route: '/' })
}

function serveIdea(left_out = 0) {
  const { day, idea } = withIdea()
  server.use(
    http.get(`*/days/${day.day}`, () => HttpResponse.json(day)),
    http.get('*/suggestions', ({ request }) => HttpResponse.json({ meal_kcal: '700', left_out, suggestions: new URL(request.url).searchParams.get('meal') === 'dinner' ? [idea] : [] })),
    http.get('*/meal-templates/5', () => HttpResponse.json(dinnerDish)),
  )
}

describe('Today on the plate', () => {
  it('a past day without any food shows no figures: nothing logged is not zero', async () => {
    server.use(http.get('*/days/:day', ({ params }) => HttpResponse.json(emptyDay(String(params.day)))))
    renderDay()
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('Nothing logged on Tuesday.')
    expect(screen.getByRole('img', { name: 'An empty plate' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Your day' })).not.toHaveTextContent('kcal')
    expect(screen.queryByRole('region', { name: 'Goals' })).not.toBeInTheDocument()
  })

  it('leads with what is missing, the energy and the plate', async () => {
    serveIdea()
    renderToday()
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('45 g of fruit or veg to go.')
    expect(screen.getByRole('region', { name: 'Your day' })).toHaveTextContent(/About 1\s580 of 2\s170 kcal, 590 left/)
    expect(screen.getByRole('img', { name: 'Your plate by weight: Apple, 150 g' })).toBeInTheDocument()
  })

  it('tries a dinner on the plate and the goals, beside what is logged, and takes it off again', async () => {
    serveIdea(34)
    renderToday()
    const user = userEvent.setup()
    const goals = await screen.findByRole('region', { name: 'Goals' })
    expect(within(goals).getByText('Fruit, veg').closest('li')).toHaveTextContent('355 of 400 g')
    const idea = await screen.findByRole('button', { name: /Salmon and lentils/ })
    await user.click(idea)
    expect(idea).toHaveAttribute('aria-expanded', 'true')
    // What is logged stays as it is; the preview speaks for itself, with its two ways out.
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('45 g of fruit or veg to go.')
    expect(screen.getByRole('region', { name: 'Your day' })).toHaveTextContent(/About 1\s580 of 2\s170 kcal, 590 left/)
    const preview = screen.getByRole('region', { name: 'Preview' })
    expect(preview).toHaveTextContent('Preview Salmon and lentils, 590 kcal')
    expect(preview).toHaveTextContent('This dinner would cover all that is left.')
    expect(screen.getByRole('img', { name: 'Your plate by weight: Apple, 150 g; Lentil, 150 g, being tried' })).toBeInTheDocument()
    expect(within(goals).getByText('Fruit, veg').closest('li')).toHaveTextContent('355 → 505 of 400 g')
    for (const text of ['Fish: makes 2 of 2 this week.', 'Its salt is not fully known.', 'Your food rules: choose halal meat.', '34 dishes left out by your food rules']) expect(screen.getByText(text)).toBeInTheDocument()
    await user.click(within(preview).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('region', { name: 'Preview' })).not.toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Your plate by weight: Apple, 150 g' })).toBeInTheDocument()
  })

  it('a dish being tried does not come back after a look at another day', async () => {
    serveIdea()
    renderToday()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /Salmon and lentils/ }))
    expect(screen.getByRole('region', { name: 'Preview' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Previous day' }))
    expect(screen.queryByRole('region', { name: 'Preview' })).not.toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Today' }))
    expect(await screen.findByRole('button', { name: /Salmon and lentils/ })).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('region', { name: 'Preview' })).not.toBeInTheDocument()
  })

  it('adds the dinner at its serving size, and undoes it', async () => {
    serveIdea()
    const sent: unknown[] = []
    const removed: string[] = []
    server.use(
      http.post('*/meals', () => HttpResponse.json({ meal_id: 77 })),
      http.post('*/meals/77/foods', async ({ request }) => {
        const { foods } = await request.json() as { foods: unknown[] }
        sent.push(...foods)
        return HttpResponse.json({ items: foods.map((_, n) => ({ item_id: 901 + n, nutrients: {} })) })
      }),
      http.delete('*/meal-items/:id', ({ params }) => { removed.push(String(params.id)); return new HttpResponse(null, { status: 204 }) }),
    )
    renderToday()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /Salmon and lentils/ }))
    await user.click(screen.getByRole('button', { name: 'Add to dinner' }))
    expect(await screen.findByText('Added to dinner')).toBeInTheDocument()
    expect(sent).toEqual([
      { product_id: 1, amount: '163', unit: 'g', quantity_source: 'user_estimate', dish: 'Salmon and lentils' },
      { product_id: 2, amount: '188', unit: 'g', quantity_source: 'user_estimate', dish: 'Salmon and lentils' },
    ])
    await user.click(screen.getByRole('button', { name: 'Undo' }))
    await waitFor(() => expect(removed).toEqual(['901', '902']))
    expect(screen.queryByText('Added to dinner')).not.toBeInTheDocument()
  })

  it('a failure stays in sight, and a retry sends the same key, so nothing is added twice', async () => {
    serveIdea()
    const keys: (string | null)[] = []
    let fail = true
    server.use(
      http.post('*/meals', () => HttpResponse.json({ meal_id: 77 })),
      http.post('*/meals/77/foods', ({ request }) => {
        keys.push(request.headers.get('Idempotency-Key'))
        if (fail) { fail = false; return HttpResponse.json({ detail: 'busy' }, { status: 503 }) }
        return HttpResponse.json({ items: [{ item_id: 1, nutrients: {} }, { item_id: 2, nutrients: {} }] })
      }),
    )
    renderToday()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /Salmon and lentils/ }))
    await user.click(screen.getByRole('button', { name: 'Add to dinner' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Nothing was added: busy')
    await user.click(screen.getByRole('button', { name: 'Add to dinner' }))
    expect(await screen.findByText('Added to dinner')).toBeInTheDocument()
    expect(keys).toHaveLength(2)
    expect(keys[1]).toBe(keys[0])
  })

  it('the amounts can be changed before adding', async () => {
    serveIdea()
    server.use(http.post('*/meals', () => HttpResponse.json({ meal_id: 77 })))
    renderToday()
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /Salmon and lentils/ }))
    await user.click(screen.getByRole('button', { name: 'Change amounts' }))
    expect(await screen.findByLabelText('Grams of Salmon')).toHaveValue('163')
  })

  it('shows ideas for the next meal only, and another meal on request', async () => {
    serveIdea()
    renderToday(12)
    const user = userEvent.setup()
    expect(await screen.findByText('No dish fits right now.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Dinner' }))
    expect(await screen.findByRole('button', { name: /Salmon and lentils/ })).toBeInTheDocument()
  })

  it('seven small plates change the day; days to come cannot be opened', async () => {
    renderDay()
    const strip = await screen.findByRole('navigation', { name: 'Days of the week' })
    expect(within(strip).getAllByRole('button')).toHaveLength(7)
    expect(within(strip).getByRole('button', { name: 'Tuesday 13 October' })).toHaveAttribute('aria-current', 'date')
    await userEvent.setup().click(within(strip).getByRole('button', { name: 'Sunday 18 October' }))
    expect(await screen.findByRole('button', { name: 'Choose date 2026-10-18' })).toBeInTheDocument()
  })

  it('without targets the goals that need them ask for them', async () => {
    server.use(http.get('*/days/:day', ({ params }) => {
      const p = emptyPicture()
      p.goals.energy = { eaten: '1580', target: null, left: null, sure: false }
      p.goals.lines = goalLines({ protein: { target: null, left: null }, saturated_fat: { target: null, left: null }, fibre: { lower: '12', upper: null, sure: false }, salt: { lower: '6.2', upper: '6.2', status: 'over', left: '0' } })
      return HttpResponse.json({ ...loggedDay(), day: String(params.day), ...p })
    }))
    renderDay()
    const goals = await screen.findByRole('region', { name: 'Goals' })
    expect(within(goals).queryByText('Protein')).not.toBeInTheDocument()
    expect(within(goals).getByRole('link', { name: 'Set your targets' })).toHaveAttribute('href', '/profile')
    expect(within(goals).getByText('Fibre').closest('li')).toHaveTextContent('≥ 12 of 30 g')
    expect(within(goals).getByText('Salt').closest('li')).toHaveTextContent('6,2 of 5 g, over')
    expect(screen.getByRole('region', { name: 'Your day' })).toHaveTextContent(/At least 1\s580 kcal/)
  })

  it('today carries the coach, a day that is over does not', async () => {
    let asked = 0
    server.use(http.get('*/coach/today', () => {
      asked++
      return HttpResponse.json({ iso_week: '2026-W42', complete_days: 1, review: null })
    }))
    const { unmount } = renderWithProviders(<DayPage />)
    expect(await screen.findByRole('region', { name: 'Your coach' })).toHaveTextContent('This week has 1.')
    unmount()
    asked = 0
    renderDay()
    await screen.findByRole('region', { name: 'Your day' })
    expect(asked).toBe(0)
  })
})
