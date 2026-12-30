import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { renderWithProviders } from '../../test/render'
import { addWeeks, isoWeekOf, localDay, weekLabel } from '../../lib/dates'
import { Route, Routes, useLocation } from 'react-router-dom'
import { CoachPage as Page } from './CoachPage'
import { handlers } from '../../test/handlers'
import type { DayView } from '../../lib/types'
import { emptyDay } from '../../test/handlers'
import { guide, ready, sheet } from './fixtures'

const Address = () => <output>{useLocation().pathname}</output>
const CoachPage = () => <><Address /><Routes><Route path="/" element={<Page />} /><Route path="/week" element={<Page />} /><Route path="/week/:isoWeek" element={<Page />} /></Routes></>
const week = isoWeekOf(localDay())
const today = localDay()
const item = { item_id: 1, name: 'Lentil, boiled' } as DayView['meals'][number]['items'][number]
/** A day with lentils on its plate. */
const lentilDay = (day: string): DayView => ({
  ...emptyDay(day), meals: [{ meal_id: 1, meal_type: 'lunch', skipped: false, items: [item] }],
  plate: { fill: '0.6', slices: [
    { name: 'Lentil', family: 'seed', group: 'pulses', lower: '200', upper: '200', share: '0.9', foods: 1, fresh: false },
    { name: null, family: 'veg', group: null, lower: '20', upper: '20', share: '0.1', foods: 3, fresh: false }] },
})
const server = setupServer(...handlers.filter((h) => !String(h.info.header).includes('coach')),
  http.get('*/week/:week', () => HttpResponse.json({ fact_sheet: sheet, complete_days: 3, cards: [], guide })),
  http.get('*/coach/weeks/:week', () => HttpResponse.json(ready)),
)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

it('shows current week review as cards', async () => {
  renderWithProviders(<CoachPage />)
  expect(await screen.findByRole('heading', { name: 'Nothing logged this week yet.', level: 1 })).toBeInTheDocument()
  expect(screen.getByText(weekLabel(week))).toBeInTheDocument()
  const title = await screen.findByRole('heading', { name: ready.review.suggestions[0].title })
  expect(title.closest('article')).toHaveTextContent(ready.review.suggestions[0].body)
  expect(screen.getByRole('button', { name: 'Helpful' })).toBeInTheDocument()
})

it('previous week arrow loads that week and next returns to current week', async () => {
  const previous = addWeeks(week, -1)
  server.use(http.get('*/week/:week', ({ params }) => HttpResponse.json({
    fact_sheet: sheet, complete_days: params.week === previous ? 2 : 3, cards: [], guide,
  })))
  renderWithProviders(<CoachPage />)
  await screen.findByText(ready.review.suggestions[0].body)
  await userEvent.click(screen.getByRole('button', { name: 'Previous week' }))
  expect(await screen.findByText(/This week has 2\./)).toBeInTheDocument()
  expect(screen.getByText(weekLabel(previous))).toBeInTheDocument()
  expect(within(screen.getByRole('region', { name: 'Your coach' })).queryByRole('button')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Next week' }))
  expect(await screen.findByText(ready.review.suggestions[0].body)).toBeInTheDocument()
})

it('shows week load errors and retries without offering generation', async () => {
  server.use(http.get('*/week/:week', () => HttpResponse.json({ detail: 'Week unavailable' }, { status: 503 })))
  renderWithProviders(<CoachPage />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Week unavailable')
  expect(screen.queryByRole('region', { name: 'Your coach' })).not.toBeInTheDocument()
  server.use(http.get('*/week/:week', () => HttpResponse.json({ fact_sheet: sheet, complete_days: 3, cards: [], guide })))
  await userEvent.click(screen.getByRole('button', { name: 'Retry loading week' }))
  expect(await screen.findByText(ready.review.suggestions[0].body)).toBeInTheDocument()
})


it('leads with what to plan, and lays the days on the table', async () => {
  server.use(http.get('*/days/:day', ({ params }) => HttpResponse.json(params.day === today ? lentilDay(today) : emptyDay(String(params.day)))))
  renderWithProviders(<CoachPage />)
  expect(await screen.findByRole('heading', { name: 'Still to plan: one oily fish and one dish of beans.', level: 1 })).toBeInTheDocument()
  const plates = within(screen.getByRole('region', { name: 'What you ate, by weight' }))
  const weekday = new Date(`${today}T12:00:00`).toLocaleDateString('en-GB', { weekday: 'long' })
  const button = plates.getByRole('button', { name: new RegExp(`^${weekday}`) })
  expect(plates.getAllByRole('button')).toHaveLength(7)
  await userEvent.click(button)
  expect(button).toHaveAttribute('aria-expanded', 'true')
  expect(plates.getByText(/Lentil and 3 small foods/)).toBeInTheDocument()
  expect(plates.getByRole('link', { name: `Open ${weekday}` })).toHaveAttribute('href', `/day/${today}`)
})

it('offers last week while this one has too few complete days', async () => {
  const previous = addWeeks(week, -1)
  server.use(http.get('*/week/:week', ({ params }) => HttpResponse.json({
    fact_sheet: sheet, complete_days: params.week === previous ? 7 : 1, cards: [], guide,
  })))
  renderWithProviders(<CoachPage />)
  await userEvent.click(await screen.findByRole('button', { name: 'Go to last week' }))
  expect(await screen.findByText(ready.review.suggestions[0].body)).toBeInTheDocument()
  expect(screen.getByText(weekLabel(previous))).toBeInTheDocument()
})

it('the address says which week, also over the new year', async () => {
  renderWithProviders(<CoachPage />, { route: '/week/2026-W52' })
  expect(await screen.findByText('21 Dec – 27 Dec')).toBeInTheDocument()
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Previous week' }))
  expect(screen.getByText('14 Dec – 20 Dec')).toBeInTheDocument()
  expect(screen.getByText('/week/2026-W51')).toBeInTheDocument()
})

it('a week that does not exist leads to this one', async () => {
  renderWithProviders(<CoachPage />, { route: '/week/2027-W53' })
  expect(await screen.findByText(weekLabel(week))).toBeInTheDocument()
  expect(screen.getByText('/week')).toBeInTheDocument()
})

it('on a phone the coach, under the guide, has a way to it that says where it stands', async () => {
  renderWithProviders(<CoachPage />)
  await userEvent.click(await screen.findByRole('button', { name: 'Go to your coach' }))
  expect(screen.getByRole('heading', { name: 'Your coach' })).toHaveFocus()
})
