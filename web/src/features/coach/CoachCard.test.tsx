import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { renderWithProviders } from '../../test/render'
import { CoachCard } from './CoachCard'
import { noted, ready } from './fixtures'

const server = setupServer(
  http.get('*/coach/weeks/:week', () => HttpResponse.json({ detail: 'no review' }, { status: 404 })),
)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

it('generate_shows_suggestions', async () => {
  server.use(http.post('*/coach/weeks/2026-W42', ({ request }) => {
    expect(request.headers.get('Authorization')).toBe('Bearer test-token')
    expect(new URL(request.url).searchParams.get('regenerate')).toBe('false')
    return HttpResponse.json(ready)
  }))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Ask your coach' }))
  expect(await screen.findByRole('heading', { name: ready.review.suggestions[0].title })).toBeInTheDocument()
})

it('why_lists_the_cited_facts_from_the_stored_review', async () => {
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json(ready)))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  await userEvent.click(await screen.findByText('Why this?'))
  expect(screen.getByText(ready.review.fact_sheet.facts[0]!.message)).toBeVisible()
})

it('unavailable_shows_the_reason_and_no_static_suggestions', async () => {
  const message = "AI suggestions are off: EU-only processing isn't available yet."
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json({
    status: 'unavailable', message,
    review: { ...ready.review, source: 'template', fallback_reason: 'none', suggestions: [] },
  })))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  expect(await screen.findByText(message)).toBeInTheDocument()
  expect(screen.queryByText(ready.review.suggestions[0].body)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Ask again' })).toBeInTheDocument()
})

it('insufficient_data_message_without_a_generate_button', async () => {
  server.use(http.post('*/coach/weeks/:week', () => HttpResponse.json({ status: 'insufficient_data', complete_days: 2 })))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Ask your coach' }))
  expect(await screen.findByText(/needs 3 complete days.*has 2/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Ask/ })).not.toBeInTheDocument()
})

it('known_insufficient_week_never_offers_generation', () => {
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={2} />)
  expect(screen.getByText(/needs 3 complete days.*has 2/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

it('nothing_to_suggest_shows_message', async () => {
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json({
    status: 'nothing_to_suggest', message: 'Nothing to suggest this week.',
    review: { ...ready.review, source: 'template', suggestions: [] },
  })))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  expect(await screen.findByText('Nothing to suggest this week.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Ask/ })).not.toBeInTheDocument()
})

it('regenerate_409_hides_button_and_preserves_suggestions', async () => {
  server.use(
    http.get('*/coach/weeks/:week', () => HttpResponse.json(ready)),
    http.post('*/coach/weeks/:week', ({ request }) => {
      expect(new URL(request.url).searchParams.get('regenerate')).toBe('true')
      return HttpResponse.json({ detail: 'Already regenerated' }, { status: 409 })
    }),
  )
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Ask again' }))
  expect(await screen.findByText(/most for one week/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Ask again' })).not.toBeInTheDocument()
  expect(screen.getByText(ready.review.suggestions[0].body)).toBeInTheDocument()
})

it('generation_two_hides_regenerate_on_reload', async () => {
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json({
    ...ready, review: { ...ready.review, generation_no: 2 },
  })))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  await screen.findByText(ready.review.suggestions[0].body)
  expect(screen.queryByRole('button', { name: 'Ask again' })).not.toBeInTheDocument()
})

it.each([['Helpful', 'up'], ['Not for me', 'down'], ["I'll try this", 'will_try']])(
  'feedback_posts_value %s', async (label, value) => {
    let body: unknown
    server.use(
      http.get('*/coach/weeks/:week', () => HttpResponse.json(ready)),
      http.post('*/coach/reviews/42/feedback', async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ id: 7, review_id: 42, suggestion_index: 0, value }, { status: 201 })
      }),
    )
    renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
    await userEvent.click(await screen.findByRole('button', { name: label }))
    expect(await screen.findByRole('button', { name: label, pressed: true })).toBeInTheDocument()
    expect(body).toEqual({ suggestion_index: 0, value })
  },
)

it('post_202_polls_GET_until_ready_without_posting_again', async () => {
  let posted = false
  let reads = 0
  let posts = 0
  server.use(
    http.get('*/coach/weeks/:week', () => {
      if (!posted) return HttpResponse.json({ detail: 'no review' }, { status: 404 })
      reads++
      return reads < 2 ? HttpResponse.json({ status: 'in_progress' }, { status: 202 }) : HttpResponse.json(ready)
    }),
    http.post('*/coach/weeks/:week', () => {
      posted = true
      posts++
      return HttpResponse.json({ status: 'in_progress' }, { status: 202 })
    }),
  )
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Ask your coach' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Reading your week')
  await waitFor(() => expect(screen.getByText(ready.review.suggestions[0].body)).toBeInTheDocument(), { timeout: 5000 })
  expect(posts).toBe(1)
  expect(reads).toBe(2)
})

it('existing_in_progress_review_polls_on_mount', async () => {
  let reads = 0
  server.use(http.get('*/coach/weeks/:week', () => {
    reads++
    return reads === 1 ? HttpResponse.json({ status: 'in_progress' }, { status: 202 }) : HttpResponse.json(ready)
  }))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  expect(await screen.findByText(/Reading your week/)).toBeInTheDocument()
  await waitFor(() => expect(screen.getByText(ready.review.suggestions[0].body)).toBeInTheDocument(), { timeout: 3500 })
})

it.each([
  ['expired', 'Your coach stopped before it was done.', 'Ask again'],
  ['outdated', 'Your food rules changed since this advice was written.', 'Ask your coach'],
])('%s: says so, stops asking the server, and can be asked afresh', async (status, message, button) => {
  let reads = 0
  server.use(
    http.get('*/coach/weeks/:week', () => { reads++; return HttpResponse.json({ status, message }) }),
    http.post('*/coach/weeks/2026-W42', ({ request }) => {
      expect(new URL(request.url).searchParams.get('regenerate')).toBe('false')
      return HttpResponse.json(ready)
    }),
  )
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  expect(await screen.findByText(message)).toBeInTheDocument()
  expect(screen.queryByText(/Reading your week/)).not.toBeInTheDocument()
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
  await new Promise((done) => setTimeout(done, 2300))
  expect(reads).toBe(1)
  await userEvent.click(screen.getByRole('button', { name: button }))
  expect(await screen.findByRole('heading', { name: ready.review.suggestions[0].title })).toBeInTheDocument()
})

it('offers nothing to someone it has no advice for', async () => {
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json({ status: 'not_offered', message: 'For adults.' })))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  expect(await screen.findByText('For adults.')).toBeInTheDocument()
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

it('cannot_be_asked_twice_while_it_answers', async () => {
  let finish = () => {}
  server.use(http.post('*/coach/weeks/:week', async () => {
    await new Promise<void>((resolve) => { finish = resolve })
    return HttpResponse.json(ready)
  }))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Ask your coach' }))
  expect(await screen.findByText(/Reading your week/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  finish()
  await screen.findByText(ready.review.suggestions[0].body)
})

it('draws a swap as before and after', async () => {
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json(ready)))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  const figure = await screen.findByRole('figure', { name: 'Sugars per 100 ml' })
  expect(within(figure).getAllByRole('listitem').map((x) => x.textContent)).toEqual(['Peach Drink 11 g', 'Peach Drink Sugarfree 0 g'])
})

it('draws where a nutrient came from, unsure shares as "up to"', async () => {
  const contributors = [
    { id: 'C1', name: 'Pineapple drink', share: ['0.31', '0.34'] }, { id: 'C2', name: 'Orange, flesh without skin, raw', share: ['0.00', '0.10'] },
  ].map((x) => ({ ...x, additions_undeclared: false, item_refs: [] }))
  const suggestion = { ...ready.review.suggestions[0], kind: 'habit', swap_ids: [] }
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json({ ...ready, review: {
    ...ready.review, suggestions: [suggestion], fact_sheet: { ...ready.review.fact_sheet, facts: [{ ...ready.review.fact_sheet.facts[0], contributors }] },
  } })))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  const figure = await screen.findByRole('figure', { name: 'Where the sugars came from' })
  expect(within(figure).getAllByRole('listitem').map((x) => x.textContent)).toEqual(['Pineapple drink 31–34 %', 'Orange up to 10 %'])
})

it('remembers the last answer to a suggestion', async () => {
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json({ ...ready, review: { ...ready.review, feedback: ['will_try'] } })))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  expect(await screen.findByRole('button', { name: "I'll try this", pressed: true })).toBeInTheDocument()
})

it('says that an AI wrote it, and before asking, what it will read', async () => {
  const { unmount } = renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  expect(await screen.findByText(/Your food rules and allergies are not sent/)).toBeInTheDocument()
  unmount()
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json(ready)))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={3} />)
  expect(await screen.findByText(/Written by AI from your log on 18 October/)).toBeInTheDocument()
})

it('a second question without an answer leaves the advice on screen', async () => {
  const message = 'No AI model is connected yet, so the coach cannot answer.'
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json({ status: 'unavailable', message, review: ready.review })))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={7} />)
  expect(await screen.findByRole('note')).toHaveTextContent(message)
  expect(screen.getByRole('heading', { name: ready.review.suggestions[0].title })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Ask again' })).toBeInTheDocument()
})

it('shows the note: the week in a sentence, the drawing, the change with its moment and its reason', async () => {
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json(noted)))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={7} />)
  const [main, second, keep] = noted.review.suggestions
  expect(await screen.findByText(main!.opening!)).toBeInTheDocument()
  expect(screen.getAllByRole('figure')).toHaveLength(1)
  const [first, idea, last] = screen.getAllByRole('article')
  expect(first).toHaveTextContent(main!.when!)
  expect(first).toHaveTextContent(main!.why!)
  expect(within(first!).getByRole('link', { name: 'Manger Bouger' })).toHaveAttribute('href', 'https://www.mangerbouger.fr')
  expect(within(first!).queryByText('Why this?')).not.toBeInTheDocument()
  expect(idea).toHaveTextContent(second!.why!)
  expect(within(idea!).getByRole('button', { name: 'Not for me' })).toBeInTheDocument()
  expect(last).toHaveTextContent(keep!.body)
  expect(within(last!).queryByRole('button')).not.toBeInTheDocument()
})

it('keeps what the figures leave open one tap away', async () => {
  const [fact] = ready.review.fact_sheet.facts
  server.use(http.get('*/coach/weeks/:week', () => HttpResponse.json({ ...noted, review: { ...noted.review, fact_sheet: { ...ready.review.fact_sheet, facts: [{ ...fact, unknown_for: ['Couscous'] }] } } })))
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={7} />)
  await userEvent.click(await screen.findByText('The figures behind it'))
  expect(screen.getByText('Not known for: Couscous')).toBeVisible()
})

it('answers the second idea as the second one', async () => {
  let body: unknown
  server.use(
    http.get('*/coach/weeks/:week', () => HttpResponse.json(noted)),
    http.post('*/coach/reviews/43/feedback', async ({ request }) => {
      body = await request.json()
      return HttpResponse.json({ id: 8, review_id: 43, suggestion_index: 1, value: 'down' }, { status: 201 })
    }),
  )
  renderWithProviders(<CoachCard isoWeek="2026-W42" completeDays={7} />)
  await userEvent.click(within(await screen.findByRole('group', { name: 'Your answer: Eggs at breakfast' })).getByRole('button', { name: 'Not for me' }))
  await waitFor(() => expect(body).toEqual({ suggestion_index: 1, value: 'down' }))
})
