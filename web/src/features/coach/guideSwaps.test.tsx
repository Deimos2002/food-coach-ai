import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import type { GuideLine, WeekResponse } from '../../lib/types'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { FoodGuide } from './FoodGuide'
import { guideLine as line, sheet } from './fixtures'
import { Swaps } from './Swaps'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const guide = (...lines: GuideLine[]) => ({ source_url: 'https://www.mangerbouger.fr', lines })
const row = (name: string) => screen.getByRole('button', { name: new RegExp(`^${name}`) })

it('shows what the log proves, and a range only when the week is known', () => {
  renderWithProviders(<FoodGuide guide={guide(
    line('pulses'),
    line('fruit_veg', { unit: 'g_per_day', target: '400', lower: '310', upper: '350', status: 'not_met' }),
    line('processed_meat', { kind: 'limit', unit: 'g', target: '150', lower: '180', upper: '240', status: 'over' }),
    line('red_meat', { kind: 'limit', unit: 'g', target: '500', lower: '120', upper: '700' }),
  )} />)
  expect(row('Beans, lentils')).toHaveAccessibleName('Beans, lentils 1 of 2 1 to go')
  expect(row('Fruit and veg')).toHaveAccessibleName('Fruit and veg 310–350 g goal 400 a day')
  expect(row('Processed meat')).toHaveAccessibleName('Processed meat 180 g over the limit of 150')
  expect(row('Red meat')).toHaveAccessibleName('Red meat 120–700 g limit 500')
})

it('sweet drinks are judged by the day, and grams are not passed off as millilitres', async () => {
  const days = [{ day: '2026-10-12', amount: '1000', foods: ['Orange juice'] }, { day: '2026-10-13', amount: '0', foods: [] }]
  renderWithProviders(<FoodGuide past guide={guide(
    line('sugary_drinks', { kind: 'limit', unit: 'ml', target: '1400', lower: '1000', upper: '1000', status: 'over', days_over: 1, approx: true, days }),
  )} />)
  expect(row('Sweet drinks')).toHaveAccessibleName('Sweet drinks ≈ 1\u202f000 ml over a glass on 1 day')
  await userEvent.setup().click(row('Sweet drinks'))
  expect(screen.getByRole('listitem')).toHaveTextContent(/Monday: Orange juice, about 1\s000 ml/)
})

it('fish is one row that also asks for an oily one', () => {
  renderWithProviders(<FoodGuide guide={guide(line('fish', { lower: '2', status: 'met' }), line('oily_fish', { target: '1', lower: '0' }))} />)
  expect(screen.getAllByRole('button')).toHaveLength(1)
  expect(row('Fish')).toHaveAccessibleName('Fish 2 of 2 an oily one to go')
})

it('a week that is over is reached, short, or not known', () => {
  renderWithProviders(<FoodGuide past guide={guide(
    line('pulses', { lower: '2', status: 'met' }), line('nuts', { unit: 'days', target: '7', lower: '3', upper: '3', status: 'not_met' }), line('wholegrain', { unit: 'days', target: '7' }),
  )} />)
  expect(row('Beans, lentils')).toHaveAccessibleName('Beans, lentils 2 of 2 reached')
  expect(row('Unsalted nuts')).toHaveAccessibleName('Unsalted nuts 3 of 7 days')
  expect(row('Whole grains')).toHaveAccessibleName('Whole grains 1 of 7 days, maybe more')
})

it('has no daily average before the first complete day', () => {
  renderWithProviders(<FoodGuide guide={guide(line('fruit_veg', { unit: 'g_per_day', target: '400', lower: '0' }))} />)
  expect(row('Fruit and veg')).toHaveAccessibleName('Fruit and veg ? goal 400 a day')
})

it('opens a row to the days and foods behind it', async () => {
  renderWithProviders(<FoodGuide guide={guide(line('pulses', { days: [
    { day: '2026-10-12', amount: '0', foods: [] }, { day: '2026-10-13', amount: '1', foods: ['Chick pea', 'Lentil'] },
  ] }))} />)
  expect(screen.queryByText(/Chick pea/)).not.toBeInTheDocument()
  await userEvent.setup().click(row('Beans, lentils'))
  expect(row('Beans, lentils')).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('listitem')).toHaveTextContent('Tuesday: Chick pea, Lentil')
})

it('lists the swaps and reads ingredients only when asked', async () => {
  let checks = 0
  server.use(http.post('*/week/2026-W42/check-swaps', () => {
    checks++
    return HttpResponse.json({ checked: 3 })
  }))
  const facts = sheet.facts.map((f) => ({ ...f, swaps: f.swaps.map((s) => ({ ...s, product_id: 12, at_store: true })) }))
  const week: WeekResponse = { fact_sheet: { ...sheet, facts }, complete_days: 3, cards: [], guide: guide(), swaps_to_check: 3 }
  renderWithProviders(<Swaps isoWeek="2026-W42" week={week} />)
  const list = screen.getByRole('region', { name: 'Swaps' })
  expect(within(list).getByRole('link', { name: 'Peach Drink Sugarfree' })).toHaveAttribute('href', '/products/12')
  expect(list).toHaveTextContent('At your store')
  expect(list).toHaveTextContent('Instead of Peach Drink: 11 → 0 g/100ml')
  expect(checks).toBe(0)
  await userEvent.setup().click(within(list).getByRole('button', { name: 'Check them now' }))
  expect(checks).toBe(1)
})
