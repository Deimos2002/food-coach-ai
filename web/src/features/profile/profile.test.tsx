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

/** A server that keeps the weigh-ins it is sent, which come with the profile or not at all. */
function weighIns(kg?: string) {
  const sent: { day: string; kg: string }[] = []
  server.use(
    http.get('*/weights/trend', () => HttpResponse.json(kg ? [{ day: '2026-11-02', kg, trend: kg, flagged: false, suggest_confirm: false }] : [])),
    http.put('*/profile', async ({ request }) => {
      const { kg: weight, day, ...rest } = await request.json() as { kg?: string; day?: string }
      if (weight === '999') return HttpResponse.json({ detail: [{ loc: ['body', 'kg'], msg: 'Too heavy', type: 'x' }] }, { status: 422 })
      if (weight && day) sent.push({ day, kg: weight })
      return HttpResponse.json(rest)
    }),
  )
  return sent
}

it('asks for the weight the targets need, and saves it as today\'s weigh-in', async () => {
  const sent = weighIns()
  server.use(http.get('*/profile', () => HttpResponse.json(profile)),
    http.get('*/targets', () => sent.length ? HttpResponse.json({ maintenance_kcal: 2759, kcal: 2319, protein_g: 144 }) : HttpResponse.json({ detail: 'no weight' }, { status: 404 })))
  renderWithProviders(<ProfilePage />)
  const user = userEvent.setup()
  const weight = await screen.findByLabelText('Weight today (kg)')
  expect(weight).toBeRequired()
  await user.type(weight, '80,4')
  await user.click(screen.getByRole('button', { name: 'Save profile' }))
  expect(await screen.findByText(/2\s*319 kcal/)).toBeInTheDocument()
  expect(sent).toEqual([{ day: localDay(), kg: '80.4' }])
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

it('says why there is no calorie target, and that the log goes on', async () => {
  server.use(http.get('*/targets', () => HttpResponse.json({ maintenance_kcal: 1052, kcal: null, protein_g: 81, withheld: 'Your weight is already low for your height.' })))
  renderWithProviders(<TargetsCard />)
  expect(await screen.findByRole('note')).toHaveTextContent('No calorie target: Your weight is already low for your height. You can go on logging as before.')
  expect(screen.queryByText('To eat')).not.toBeInTheDocument()
  expect(screen.getByText(/1\s*052 kcal/)).toBeInTheDocument()
})

it('shows no figure at all when the formula does not fit the person', async () => {
  server.use(http.get('*/targets', () => HttpResponse.json({ maintenance_kcal: null, kcal: null, protein_g: null, withheld: 'For adults only.' })))
  renderWithProviders(<TargetsCard />)
  expect(await screen.findByText(/For adults only/)).toBeInTheDocument()
  expect(screen.queryByText(/ kcal/)).not.toBeInTheDocument()
})

it('says how sure the targets are and where the protein goal comes from', async () => {
  const learned = { used: false, logged_days: 0, weigh_ins: 1, plus_minus_kcal: 400, formula_kcal: 1900, formula_plus_minus_kcal: 400 }
  server.use(http.get('*/targets', () => HttpResponse.json({ maintenance_kcal: 1568, kcal: 1200, protein_g: 108, floor: true, withheld: null, protein_per_kg: '1.8', protein_reference_g: 50, learned })))
  renderWithProviders(<TargetsCard />)
  expect(await screen.findByText(/give or take 400 kcal/)).toBeInTheDocument()
  expect(screen.getByText(/the least the app suggests/)).toBeInTheDocument()
  expect(screen.getByText(/1,8 g per kg of weight.*The reference for adults is 50 g a day.*not a lack of protein/)).toBeInTheDocument()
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
