import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { server } from '../../test/handlers'
import { renderWithProviders } from '../../test/render'
import type { WeightTrendPoint } from '../../lib/types'
import { WeightPanel } from './WeightPanel'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' } as Parameters<typeof server.listen>[0]))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const point = (day: string, kg: string, trend = kg, rest: Partial<WeightTrendPoint> = {}): WeightTrendPoint => ({ day, kg, trend, flagged: false, suggest_confirm: false, ...rest })
function show(points: WeightTrendPoint[]) {
  server.use(http.get('*/weights/trend', () => HttpResponse.json(points)))
  return renderWithProviders(<WeightPanel today="2027-01-15" />)
}

it('leads with the trend and how far it has moved', async () => {
  show([point('2026-10-20', '82.0', '81.50'), point('2026-12-01', '80.1', '80.40'), point('2027-01-14', '80.2', '79.80')])
  expect(await screen.findByText('79,8 kg', { selector: 'strong' })).toBeInTheDocument()
  // The first weigh-in is before the twelve weeks shown.
  expect(screen.getByText('0,6 kg less than in December')).toBeInTheDocument()
})

it('says so when it has not moved, and names the day within one month', async () => {
  const first = show([point('2026-12-01', '80', '80.00'), point('2027-01-14', '80', '80.03')])
  expect(await screen.findByText('The same as in December')).toBeInTheDocument()
  first.unmount()
  show([point('2027-01-04', '80', '80.00'), point('2027-01-14', '81', '80.50')])
  expect(await screen.findByText('0,5 kg more than on 4 January')).toBeInTheDocument()
})

it('reads each weigh-in with the arrow keys', async () => {
  const user = userEvent.setup()
  show([point('2026-12-01', '80.1', '80.40'), point('2027-01-14', '80.2', '79.80')])
  const chart = await screen.findByRole('img', { name: /^Weight trend: 80,4 kg on 1 Dec, 79,8 kg on 14 Jan$/ })
  chart.focus()
  await user.keyboard('{ArrowRight}{ArrowLeft}')
  expect(screen.getByRole('status')).toHaveTextContent('80,4 kg1 Dec, weighed 80,1')
})

it('a first weigh-in is saved and shown at once', async () => {
  let saved = false
  server.use(
    http.get('*/weights/trend', () => HttpResponse.json(saved ? [point('2027-01-15', '72.5')] : [])),
    http.put('*/weights/2027-01-15', () => { saved = true; return HttpResponse.json({ day: '2027-01-15', kg: '72.5' }) }),
  )
  renderWithProviders(<WeightPanel today="2027-01-15" />)
  expect(await screen.findByText('No weight yet. Weigh yourself in the morning, a few times a week.')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText("Today's weight (kg)"), '72,5')
  await userEvent.click(screen.getByRole('button', { name: 'Log weight' }))
  expect(await screen.findByText('Weight saved.')).toBeInTheDocument()
  expect((await screen.findAllByText('72,5 kg')).length).toBeGreaterThan(0)
  expect(screen.getByLabelText("Today's weight (kg)")).toHaveValue('')
})

it('a second weight on the same day asks before replacing', async () => {
  const requests: { replace: string | null; body: unknown }[] = []
  server.use(http.put('*/weights/2027-01-15', async ({ request }) => {
    const replace = new URL(request.url).searchParams.get('replace')
    requests.push({ replace, body: await request.json() })
    return replace === 'true' ? HttpResponse.json({ day: '2027-01-15', kg: '72.5' }) : HttpResponse.json({ detail: 'weight exists' }, { status: 409 })
  }))
  show([])
  const user = userEvent.setup()
  await user.type(screen.getByLabelText("Today's weight (kg)"), '72,5')
  await user.click(screen.getByRole('button', { name: 'Log weight' }))
  expect(await screen.findByText("Replace today's weight?")).toBeInTheDocument()
  expect(requests).toHaveLength(1)
  await user.click(screen.getByRole('button', { name: 'Replace' }))
  await waitFor(() => expect(requests).toEqual([
    { replace: 'false', body: { kg: '72.5' } }, { replace: 'true', body: { kg: '72.5' } },
  ]))
})

it('the table stays closed until asked for, and opens by itself when a weigh-in needs a look', async () => {
  const first = show([point('2027-01-13', '72.6'), point('2027-01-14', '72.4')])
  expect(await screen.findByRole('button', { name: 'Edit weight of 14 Jan' })).not.toBeVisible()
  await userEvent.click(screen.getByText('Show as a table'))
  expect(screen.getByRole('button', { name: 'Edit weight of 14 Jan' })).toBeVisible()
  first.unmount()

  let confirmed = false
  server.use(http.post('*/weights/2027-01-14/confirm', () => { confirmed = true; return HttpResponse.json({ day: '2027-01-14', confirmed: true }) }))
  show([point('2027-01-13', '72.6'), point('2027-01-14', '78', '72.60', { flagged: true, suggest_confirm: true })])
  expect(await screen.findByText('Far from the trend, so left out of it.')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'It is right' }))
  await waitFor(() => expect(confirmed).toBe(true))
})

it('a weigh-in is corrected in place, and deleted only after a second yes', async () => {
  let edited: unknown
  let deleted = false
  server.use(
    http.put('*/weights/2027-01-12', async ({ request }) => {
      expect(new URL(request.url).searchParams.get('replace')).toBe('true')
      edited = await request.json()
      return HttpResponse.json({ day: '2027-01-12', kg: '72.5' })
    }),
    http.delete('*/weights/2027-01-12', () => { deleted = true; return new HttpResponse(null, { status: 204 }) }),
  )
  const { queryClient } = show([point('2027-01-12', '75.2')])
  queryClient.setQueryData(['targets', '2027-01-13'], {})
  const user = userEvent.setup()
  await user.click(await screen.findByText('Show as a table'))
  await user.click(screen.getByRole('button', { name: 'Edit weight of 12 Jan' }))
  const input = screen.getByLabelText('Weight on 12 Jan (kg)')
  expect(input).toHaveValue('75,2')
  await user.clear(input)
  await user.type(input, '72,5')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(edited).toEqual({ kg: '72.5' }))
  await waitFor(() => expect(queryClient.getQueryState(['targets', '2027-01-13'])?.isInvalidated).toBe(true))

  await user.click(await screen.findByRole('button', { name: 'Edit weight of 12 Jan' }))
  await user.click(screen.getByRole('button', { name: 'Delete' }))
  expect(deleted).toBe(false)
  await user.click(screen.getByRole('button', { name: 'Yes, delete it' }))
  await waitFor(() => expect(deleted).toBe(true))
})

it('lists the last thirty weigh-ins, newest first', async () => {
  show(Array.from({ length: 31 }, (_, i) => point(i === 0 ? '2026-11-30' : `2026-12-${String(i).padStart(2, '0')}`, '72')))
  const rows = within(await screen.findByRole('table', { name: 'Weigh-ins', hidden: true })).getAllByRole('row', { hidden: true }).slice(1)
  expect(rows).toHaveLength(30)
  expect(rows[0]).toHaveTextContent('30 Dec')
  expect(rows[29]).toHaveTextContent('1 Dec')
})
