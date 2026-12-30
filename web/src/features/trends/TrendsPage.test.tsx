import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { trends, trendsWeek } from '../../test/trends'
import type { Trends } from '../../lib/types'
import { TrendsPage } from './TrendsPage'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const show = (body: Trends) => {
  server.use(http.get('*/trends', () => HttpResponse.json(body)))
  renderWithProviders(<TrendsPage today="2027-01-15" />)
}
const row = (table: HTMLElement, name: string) => within(within(table).getByRole('rowheader', { name }).closest('tr')!).getAllByRole('cell').map((x) => x.textContent)

it('opens on one sentence, and asks for the twelve weeks up to today', async () => {
  const asked: string[] = []
  server.use(http.get('*/trends', ({ request }) => {
    asked.push(new URL(request.url).search)
    return HttpResponse.json(trends({ 0: trendsWeek, 11: trendsWeek }, { since: '2026-10-26', changes: { fibre: 'up', sugars: 'down' } }))
  }))
  renderWithProviders(<TrendsPage today="2027-01-15" />)
  expect(await screen.findByRole('heading', { level: 1, name: 'Fibre is up and sugar is down since October.' })).toBeInTheDocument()
  expect(asked).toEqual(['?day=2027-01-15&weeks=12'])
})

it('fills one plate a week by its share of the goal, and leaves a week without a log empty', async () => {
  show(trends({
    10: (start) => {
      const week = trendsWeek(start, { fruit_veg: '100', processed_meat: '180', sugary_drinks: '1000' })
      return { ...week, guide: week.guide.map((x) => (x.key === 'processed_meat' ? { ...x, status: 'over' } : x.key === 'sugary_drinks' ? { ...x, status: 'over', days_over: 1 } : x)) }
    },
    11: (start) => trendsWeek(start, { fruit_veg: '400', fish: '1' }),
  }))
  const plates = await screen.findByRole('group', { name: 'Fruit and veg' })
  const marks = [...plates.children] as HTMLElement[]
  expect(marks).toHaveLength(12)
  expect(marks[0]).toHaveClass('gap')
  // A quarter of the goal is a quarter of the plate, so half of its radius.
  expect(marks[10]!.style.getPropertyValue('--q')).toBe('35.0%')
  expect(marks[11]!.style.getPropertyValue('--q')).toBe('70.0%')
  expect(screen.getByRole('group', { name: 'Processed meat' }).children[10]).toHaveClass('over')
  expect(screen.queryByRole('group', { name: /oily/i })).not.toBeInTheDocument()

  fireEvent.pointerEnter(marks[10]!)
  expect(screen.getByText('Not known, 5 complete days of 7: 25% of the goal')).toBeInTheDocument()
  expect(screen.getByText('Fruit and veg, week of 4 Jan')).toBeInTheDocument()
  fireEvent.pointerEnter(marks[0]!)
  expect(screen.getByText('Nothing logged')).toBeInTheDocument()
  // A litre in one day is over a glass a day, whatever its share of the week.
  const drinks = screen.getByRole('group', { name: 'Sweet drinks' }).children[10]!
  expect(drinks).toHaveClass('over')
  fireEvent.pointerEnter(drinks)
  expect(screen.getByText('Over a glass on 1 day: 71% of the limit')).toBeInTheDocument()
  // The running week is not over, so it must not pass for a drop.
  fireEvent.pointerEnter(marks[11]!)
  expect(screen.getByText('Fruit and veg, this week so far')).toBeInTheDocument()
})

it('says at least when a week could hold more', async () => {
  show(trends({ 11: (start) => {
    const week = trendsWeek(start, { pulses: '1' }, { complete_days: 0, averages: null })
    return { ...week, guide: week.guide.map((x) => ({ ...x, upper: null })) }
  } }))
  fireEvent.pointerEnter((await screen.findByRole('group', { name: 'Beans, lentils' })).children[11]!)
  expect(screen.getByText('Not known, 0 complete days of 7: at least 50% of the goal')).toBeInTheDocument()
  fireEvent.pointerEnter(screen.getByRole('group', { name: 'Fish' }).children[11]!)
  expect(screen.getByText('None logged')).toBeInTheDocument()
  // Fruit and veg is a daily average, so without a complete day it is not known.
  fireEvent.pointerEnter(screen.getByRole('group', { name: 'Fruit and veg' }).children[11]!)
  expect(screen.getByText('No complete day')).toBeInTheDocument()
})

it('has the food guide and the averages as tables', async () => {
  const user = userEvent.setup()
  show(trends({ 11: (start) => trendsWeek(start, { fruit_veg: '300' }, {
    averages: { fibre: { lower: '24', sure: false }, sugars: { lower: '46', upper: '52', sure: false }, saturated_fat: { lower: '25', sure: true }, salt: { lower: '5.3', sure: true } },
  }) }))
  await screen.findByRole('group', { name: 'Fruit and veg' })
  for (const summary of screen.getAllByText('Show as a table')) await user.click(summary)
  expect(row(screen.getByRole('table', { name: /food guide/i }), 'Fruit and veg').slice(-2)).toEqual(['–', '75%'])
  const averages = screen.getByRole('table', { name: /daily average/i })
  expect(row(averages, '11 Jan')).toEqual(['5', '≥ 24 g', '46–52 g', '25 g', '5,3 g'])
  expect(row(averages, '4 Jan')).toEqual(['0', '–', '–', '–', '–'])
  expect(screen.getAllByText('This week: 5 complete days')).toHaveLength(4)
})

it('reads each week of a chart with the arrow keys', async () => {
  const user = userEvent.setup()
  show(trends({ 9: trendsWeek, 11: (start) => trendsWeek(start, {}, { complete_days: 1, averages: { ...trendsWeek(start).averages!, fibre: { lower: '24', sure: false } } }) }))
  const chart = await screen.findByRole('img', { name: 'Fibre: at least 24 g a day in the last week with a complete day, goal 30 g' })
  chart.focus()
  await user.keyboard('{ArrowLeft}')
  expect(screen.getByRole('status')).toHaveTextContent('At least 24 g a dayWeek of 11 Jan, 1 complete day')
  // The week in between has no complete day, so it has no reading.
  await user.keyboard('{ArrowLeft}')
  expect(screen.getByRole('status')).toHaveTextContent('20 g a dayWeek of 28 Dec, 5 complete days')
  await user.tab()
  expect(screen.queryByText('20 g a day')).not.toBeInTheDocument()
})

it('before the first complete day there is one sentence, not four empty charts', async () => {
  show(trends({ 11: (start) => ({ ...trendsWeek(start), complete_days: 0, averages: null }) }))
  expect(await screen.findByText('Averages start with your first complete day.')).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Fibre' })).not.toBeInTheDocument()
})

it('without a profile the saturated fat limit and the energy figure ask for targets', async () => {
  show(trends({ 11: trendsWeek }, { targets: { fibre: '30', sugars: '100', saturated_fat: null, salt: '5' } }))
  expect(await screen.findByRole('img', { name: 'Saturated fat: 25 g a day in the last week with a complete day' })).toBeInTheDocument()
  for (const link of await screen.findAllByRole('link', { name: 'Set your targets' })) expect(link).toHaveAttribute('href', '/profile')
  expect(screen.getAllByRole('link', { name: 'Set your targets' })).toHaveLength(2)
})

const learned = { used: true, logged_days: 24, weigh_ins: 9, plus_minus_kcal: 130, formula_kcal: 2480, formula_plus_minus_kcal: 400 }

it('puts your own burn next to the formula once it has learned', async () => {
  server.use(http.get('*/targets', () => HttpResponse.json({ kcal: 2170, protein_g: 122, maintenance_kcal: 2388, learned })))
  show(trends())
  expect(await screen.findByText(/^About 2\s390 kcal, learned from your own meals and weight\./)).toBeInTheDocument()
  expect(screen.getByRole('img', { name: /^Standard formula: 2\s080 to 2\s880 kcal\. Yours: 2\s260 to 2\s520 kcal\.$/ })).toBeInTheDocument()
})

it('until then it says what it still needs', async () => {
  server.use(http.get('*/targets', () => HttpResponse.json({ kcal: 2170, protein_g: 122, maintenance_kcal: 2480, learned: { ...learned, used: false, logged_days: 3, weigh_ins: 1, plus_minus_kcal: 400 } })))
  show(trends())
  expect(await screen.findByText(/^About 2\s480 kcal by the standard formula\./)).toHaveTextContent('Your own figure takes 10 complete days and 6 weigh-ins over four weeks. So far: 3 and 1.')
  expect(screen.getByRole('img', { name: /^Standard formula: 2\s080 to 2\s880 kcal\.$/ })).toBeInTheDocument()
})

it('a failed load can be tried again', async () => {
  let fail = true
  server.use(http.get('*/trends', () => fail ? HttpResponse.json({ detail: 'broken' }, { status: 500 }) : HttpResponse.json(trends({}))))
  renderWithProviders(<TrendsPage today="2027-01-15" />)
  await screen.findByRole('alert')
  fail = false
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Nothing logged in the last twelve weeks.' })).toBeInTheDocument()
})
