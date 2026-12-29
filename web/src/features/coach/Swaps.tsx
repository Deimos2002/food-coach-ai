import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { checkSwaps } from '../../lib/api'
import { formatDec } from '../../lib/format'
import type { WeekResponse } from '../../lib/types'
import { Button } from '../../ui/Button'

/** Better products for what weighed most on the week, all checked against the food rules. */
export function Swaps({ isoWeek, week }: { isoWeek: string; week: WeekResponse }) {
  const qc = useQueryClient()
  const check = useMutation({
    mutationFn: () => checkSwaps(isoWeek),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['week', isoWeek] }),
  })
  const swaps = week.fact_sheet.facts.flatMap((fact) => fact.swaps.map((swap) => ({
    ...swap, instead: fact.contributors.find((c) => c.id === swap.for)?.name,
  })))
  const waiting = week.swaps_to_check ?? 0
  if (!swaps.length && !waiting) return null
  return <section className="week-swaps" aria-label="Swaps">
    <h2>Swaps to try</h2>
    <ul>
      {swaps.map((swap) => <li key={swap.id}>
        <p>{swap.product_id !== undefined ? <Link to={`/products/${swap.product_id}`}>{swap.name}</Link> : swap.name}
          {swap.at_store && <span className="chip">At your store</span>}</p>
        <p>{swap.instead && `Instead of ${swap.instead}: `}{formatDec(swap.values.from_lower)} → {formatDec(swap.values.to_upper)} {swap.values.unit}</p>
      </li>)}
    </ul>
    {waiting > 0 && <>
      <p>{waiting} more {waiting === 1 ? 'product needs its' : 'products need their'} ingredients read before your food rules allow {waiting === 1 ? 'it' : 'them'}.</p>
      <Button variant="secondary" disabled={check.isPending} onClick={() => check.mutate()}>{check.isPending ? 'Reading ingredients…' : 'Check them now'}</Button>
    </>}
    {check.error && <p role="alert">{check.error.message}</p>}
  </section>
}
