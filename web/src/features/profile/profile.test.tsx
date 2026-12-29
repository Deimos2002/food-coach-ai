import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { cleanup, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { localDay } from '../../lib/dates'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import { ProfilePage } from './ProfilePage'
import { TargetsCard } from './TargetsCard'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => { cleanup(); server.resetHandlers() })
afterAll(() => server.close())

const profile = { sex: 'male', birth_year: 1996, height_cm: '180', activity: '1.55', goal: 'lose', pace_pct_per_week: '0.5' }

/** A server that keeps the weigh-ins it is sent. */
function weighIns(kg?: string) {
  const sent: { day: string; kg: string; replace: string | null }[] = []
  server.use(
    http.get('*/weights/trend', () => HttpResponse.json(kg ? [{ day: '2026-11-02', kg, trend: kg, flagged: false, suggest_confirm: false }] : [])),
    http.put('*/weights/:day', async ({ request, params }) => {
      const body = await request.json() as { kg: string }
      sent.push({ day: String(params.day), kg: body.kg, replace: new URL(request.url).searchParams.get('replace') })
      return body.kg === '999' ? HttpResponse.json({ detail: [{ loc: ['body', 'kg'], msg: 'Too heavy', type: 'x' }] }, { status: 422 }) : HttpResponse.json({ day: params.day, kg: body.kg })
    }),
  )
  return sent
}

it('asks for the weight the targets need, and saves it as today\'s weigh-in', async () => {
  const sent = weighIns()
  server.use(http.get('*/profile', () => HttpResponse.json(profile)), http.put('*/profile', () => HttpResponse.json(profile)),
    http.get('*/targets', () => sent.length ? HttpResponse.json({ maintenance_kcal: 2759, kcal: 2319, protein_g: 144 }) : HttpResponse.json({ detail: 'no weight' }, { status: 404 })))
  renderWithProviders(<ProfilePage />)
  const user = userEvent.setup()
  const weight = await screen.findByLabelText('Weight today (kg)')
  expect(weight).toBeRequired()
  await user.type(weight, '80,4')
  await user.click(screen.getByRole('button', { name: 'Save profile' }))
  expect(await screen.findByText(/2\s*319 kcal/)).toBeInTheDocument()
  expect(sent).toEqual([{ day: localDay(), kg: '80.4', replace: 'true' }])
})

it('shows the last weigh-in, and does not log it again when left alone', async () => {
  const sent = weighIns('79.60')
  let saves = 0
  server.use(http.get('*/profile', () => HttpResponse.json(profile)), http.put('*/profile', () => { saves++; return HttpResponse.json(profile) }))
  renderWithProviders(<ProfilePage />)
  expect(await screen.findByLabelText('Weight today (kg)')).toHaveValue('79,6')
  await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
  expect(await screen.findByText('Profile saved.')).toBeInTheDocument()
  expect(saves).toBe(1)
  expect(sent).toEqual([])
})

it('a weight the server refuses is explained on its field', async () => {
  weighIns()
  server.use(http.get('*/profile', () => HttpResponse.json(profile)))
  renderWithProviders(<ProfilePage />)
  const weight = await screen.findByLabelText('Weight today (kg)')
  await userEvent.type(weight, '999')
  await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
  await waitFor(() => expect(weight).toHaveAccessibleDescription('Too heavy'))
})

it('profile_422_shown_on_field', async () => {
  server.use(
    http.get('*/profile', () => HttpResponse.json(profile)),
    http.get('*/weights/trend', () => HttpResponse.json([{ day: '2026-11-02', kg: '80', trend: '80', flagged: false, suggest_confirm: false }])),
    http.put('*/profile', () => HttpResponse.json({ detail: [{ loc: ['body', 'height_cm'], msg: 'Height is invalid', type: 'value_error' }] }, { status: 422 })),
    http.get('*/targets', () => HttpResponse.json({ detail: 'no weight' }, { status: 404 })),
  )
  renderWithProviders(<ProfilePage />)
  const user = userEvent.setup()
  await screen.findByDisplayValue('180')
  await user.click(screen.getByRole('button', { name: 'Save profile' }))
  await waitFor(() => expect(screen.getByLabelText('Height (cm)')).toHaveAccessibleDescription('Height is invalid'))
})

it('targets_missing_inputs_message', async () => {
  server.use(http.get('*/targets', () => HttpResponse.json({ detail: 'no profile set' }, { status: 404 })))
  renderWithProviders(<TargetsCard />)
  expect(await screen.findByText('Save your height, birth year and weight to see your targets.')).toBeInTheDocument()
})

it('targets_render_integer_responses_through_display_helpers', async () => {
  server.use(http.get('*/targets', () => HttpResponse.json({ maintenance_kcal: 2759, kcal: 2319, protein_g: 144 })))
  renderWithProviders(<TargetsCard />)
  expect(await screen.findByText(/2\s*759 kcal/)).toBeInTheDocument()
  expect(screen.getByText(/2\s*319 kcal/)).toBeInTheDocument()
  expect(screen.getByText('144 g')).toBeInTheDocument()
})

it('profile_sends_decimal_strings_and_refreshes_targets', async () => {
  let body: unknown
  server.use(
    http.get('*/profile', () => HttpResponse.json(profile)),
    http.get('*/targets', () => HttpResponse.json({ detail: 'no weight' }, { status: 404 })),
    http.get('*/weights/trend', () => HttpResponse.json([{ day: '2026-11-02', kg: '80', trend: '80', flagged: false, suggest_confirm: false }])),
    http.put('*/profile', async ({ request }) => { body = await request.json(); return HttpResponse.json(profile) }),
  )
  const { queryClient } = renderWithProviders(<ProfilePage />)
  queryClient.setQueryData(['targets', '2000-01-01'], {})
  const user = userEvent.setup()
  const height = await screen.findByLabelText('Height (cm)')
  await user.clear(height)
  await user.type(height, '180,5')
  await user.selectOptions(screen.getByLabelText('Activity'), '1.725')
  await user.click(screen.getByRole('button', { name: 'Save profile' }))
  await waitFor(() => expect(body).toEqual({ ...profile, height_cm: '180.5', activity: '1.725' }))
  await waitFor(() => expect(queryClient.getQueryState(['targets', '2000-01-01'])?.isInvalidated).toBe(true))
})

it('asks how fast only when the weight should change', async () => {
  weighIns('80')
  let body: unknown
  server.use(http.get('*/profile', () => HttpResponse.json({ ...profile, goal: 'maintain' })), http.put('*/profile', async ({ request }) => { body = await request.json(); return HttpResponse.json(profile) }))
  renderWithProviders(<ProfilePage />)
  const user = userEvent.setup()
  expect(await screen.findByRole('button', { name: 'Stay' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.queryByLabelText(/a week/)).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Go down' }))
  expect(screen.getByLabelText(/a week/)).toHaveValue('0,5')
  await user.click(screen.getByRole('button', { name: 'Save profile' }))
  await waitFor(() => expect(body).toEqual({ ...profile, goal: 'lose' }))
})
