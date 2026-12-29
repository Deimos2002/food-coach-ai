import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import type { GuideLine, WeekResponse } from '../../lib/types'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { FoodGuide } from './FoodGuide'
import { sheet } from './fixtures'
import { Swaps } from './Swaps'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const line = (some: Partial<GuideLine>): GuideLine =>
  ({ key: 'pulses', kind: 'reach', unit: 'times', target: '2', lower: '1', upper: null, status: 'open', foods: [], ...some })

it('shows what the log proves, and a range only when the week is known', () => {
  renderWithProviders(<FoodGuide guide={{ source_url: 'https://www.mangerbouger.fr', lines: [
    line({}),
    line({ key: 'fruit_veg', unit: 'g_per_day', target: '400', lower: '310', upper: '350', status: 'not_met' }),
    line({ key: 'processed_meat', kind: 'limit', unit: 'g', target: '150', lower: '180', upper: '240', status: 'over' }),
  ] }} />)
  const row = (name: string) => screen.getByText(name).parentElement!
  expect(row('Lentils, beans, chickpeas')).toHaveTextContent('1 of 2 timesSo far')
  expect(row('Fruit and vegetables')).toHaveTextContent('310–350 of 400 g a day on averageNot reached')
  expect(row('Processed meat')).toHaveTextContent('180 g, limit 150 gOver the limit')
})

it('lists the swaps and reads ingredients only when asked', async () => {
  let checks = 0
  server.use(http.post('*/week/2026-W42/check-swaps', () => {
    checks++
    return HttpResponse.json({ checked: 3 })
  }))
  const facts = sheet.facts.map((f) => ({ ...f, swaps: f.swaps.map((s) => ({ ...s, product_id: 12, at_store: true })) }))
  const week: WeekResponse = { fact_sheet: { ...sheet, facts }, complete_days: 3, cards: [], swaps_to_check: 3 }
  renderWithProviders(<Swaps isoWeek="2026-W42" week={week} />)
  const list = screen.getByRole('region', { name: 'Swaps' })
  expect(within(list).getByRole('link', { name: 'Peach Drink Sugarfree' })).toHaveAttribute('href', '/products/12')
  expect(list).toHaveTextContent('At your store')
  expect(list).toHaveTextContent('Instead of Peach Drink: 11 → 0 g/100ml')
  expect(checks).toBe(0)
  await userEvent.setup().click(within(list).getByRole('button', { name: 'Check them now' }))
  expect(checks).toBe(1)
})
