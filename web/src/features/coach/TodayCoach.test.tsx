import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import type { CoachFeedbackValue } from '../../lib/types'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { noted, ready } from './fixtures'
import { TodayCoach } from './TodayCoach'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const [first] = ready.review.suggestions
const second = { ...first, title: 'Keep the crisps for the weekend', body: 'Aim for 2 days next week.' }
const answers = (complete_days: number, feedback?: (CoachFeedbackValue | null)[]) => server.use(http.get('*/coach/today', ({ request }) => {
  expect(new URL(request.url).searchParams.get('day')).toBe('2026-10-21')
  return HttpResponse.json({ iso_week: '2026-W42', complete_days, review: feedback ? { ...ready.review, suggestions: [first, second], feedback } : null })
}))
const show = () => renderWithProviders(<TodayCoach day="2026-10-21" />)

it('shows the most important advice that was not turned down', async () => {
  answers(3, ['down', null])
  show()
  expect(await screen.findByRole('heading', { name: second.title })).toBeInTheDocument()
  expect(screen.queryByText(first.title)).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'See why' })).toHaveAttribute('href', '/week/2026-W42')
})

it('keeps to the advice that is being tried', async () => {
  answers(3, [null, 'will_try'])
  show()
  expect(await screen.findByRole('heading', { name: second.title })).toBeInTheDocument()
  expect(screen.getByText('You are trying this')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: "I'll try this" })).not.toBeInTheDocument()
})

it('moves on to the next advice when one is not for you', async () => {
  answers(3, [null, null])
  let body: unknown
  server.use(http.post('*/coach/reviews/42/feedback', async ({ request }) => {
    body = await request.json()
    answers(3, ['down', null])
    return HttpResponse.json({ id: 1, review_id: 42, suggestion_index: 0, value: 'down' }, { status: 201 })
  }))
  show()
  await screen.findByRole('heading', { name: first.title })
  await userEvent.click(screen.getByRole('button', { name: 'Not for me' }))
  expect(await screen.findByRole('heading', { name: second.title })).toBeInTheDocument()
  expect(body).toEqual({ suggestion_index: 0, value: 'down' })
})

it('goes away when all of it was turned down', async () => {
  answers(3, ['down', 'down'])
  const { queryClient } = show()
  await expect.poll(() => queryClient.isFetching()).toBe(0)
  expect(screen.queryByRole('region', { name: 'Your coach' })).not.toBeInTheDocument()
})

it('offers to ask once a week has enough complete days', async () => {
  answers(3)
  show()
  expect(await screen.findByText(/can read last week/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Ask your coach' })).toHaveAttribute('href', '/week/2026-W42')
})

it('says how many complete days it still needs', async () => {
  answers(1)
  show()
  expect(await screen.findByText(/needs 3 complete days in a week/)).toBeInTheDocument()
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})

it('says why when it has no advice for this person', async () => {
  server.use(http.get('*/coach/today', () => HttpResponse.json({ iso_week: '2026-W42', complete_days: 4, review: null, message: 'Targets are for adults.' })))
  show()
  expect(await screen.findByText('Targets are for adults.')).toBeInTheDocument()
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})

it('never gets in the way of the day when it cannot load', async () => {
  server.use(http.get('*/coach/today', () => HttpResponse.json({ detail: 'down' }, { status: 503 })))
  const { queryClient, container } = show()
  await expect.poll(() => queryClient.isFetching()).toBe(0)
  expect(container).toBeEmptyDOMElement()
})

const note = (feedback: (CoachFeedbackValue | null)[]) => server.use(http.get('*/coach/today', () =>
  HttpResponse.json({ iso_week: '2026-W42', complete_days: 7, review: { ...noted.review, feedback } })))

it('says what to do and when, then only the reminder once it is being tried', async () => {
  const [step] = noted.review.suggestions
  note([null, null, null])
  const { unmount } = show()
  expect(await screen.findByText(step!.when!)).toBeInTheDocument()
  expect(screen.getByText(step!.body)).toBeInTheDocument()
  unmount()
  note(['will_try', null, null])
  show()
  expect(await screen.findByText('You are trying this')).toBeInTheDocument()
  expect(screen.getByText(step!.when!)).toBeInTheDocument()
  expect(screen.queryByText(step!.body)).not.toBeInTheDocument()
})

it('does not offer to try what already goes well', async () => {
  note(['down', 'down', null])
  const { queryClient } = show()
  await expect.poll(() => queryClient.isFetching()).toBe(0)
  expect(screen.queryByRole('region', { name: 'Your coach' })).not.toBeInTheDocument()
})
