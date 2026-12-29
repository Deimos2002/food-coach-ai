import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useLocation, useNavigate } from 'react-router-dom'
import { getDay } from '../../lib/api'
import { localDay } from '../../lib/dates'
import { mealFor } from '../day/mealFor'
import { mealsToCome } from '../day/mealsToCome'

/** Always on screen: opens Add on the next meal of the day in view, or of today. */
export function LogBar() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const open = useMutation({
    mutationFn: async (scan: boolean) => {
      const today = localDay()
      const day = /^\/day\/(\d{4}-\d{2}-\d{2})$/.exec(pathname)?.[1] ?? today
      const { meals } = await qc.fetchQuery({ queryKey: ['day', day], queryFn: () => getDay(day) })
      // Another day has no clock: its first meal without food. All eaten: a snack.
      const type = mealsToCome(meals, day === today ? new Date().getHours() : 0)[0] ?? 'snack'
      return { to: `/add/${day}/${await mealFor(day, type, meals)}`, scan }
    },
    onSuccess: ({ to, scan }) => navigate(to, { state: scan ? { scan } : null }),
  })
  if (pathname.startsWith('/add/')) return null
  return <div className="log-bar">
    {open.error && <p role="alert">{open.error.message}</p>}
    <div>
      <button type="button" disabled={open.isPending} onClick={() => open.mutate(false)}>What did you eat?</button>
      <button type="button" disabled={open.isPending} aria-label="Scan a barcode" onClick={() => open.mutate(true)}>
        <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M8 8v8M12 8v8M16 8v8" /></svg>
      </button>
    </div>
  </div>
}
