import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, putWeight, weightTrend } from '../../lib/api'
import { addDays, localDay } from '../../lib/dates'
import { formatDec, trendChange } from '../../lib/format'
import type { IsoDay, WeightTrendPoint } from '../../lib/types'
import { Button } from '../../ui/Button'
import { sinceText } from '../trends/trendsSentence'
import { WeightChart } from './WeightChart'
import { WeightTable } from './WeightTable'
import './weight.css'

/** "1,7 kg less than in October" */
function changeText([first, ...rest]: WeightTrendPoint[], today: IsoDay): string {
  if (!first || !rest.length) return ''
  const change = Number(trendChange(first.trend, rest.at(-1)!.trend))
  const then = `${first.day.slice(0, 7) === today.slice(0, 7) ? 'on' : 'in'} ${sinceText(first.day, today)}`
  return Math.abs(change) < .05 ? `The same as ${then}` : `${formatDec(String(Math.abs(change)))} kg ${change < 0 ? 'less' : 'more'} than ${then}`
}

export function WeightPanel({ today = localDay() }: { today?: IsoDay }) {
  const cache = useQueryClient()
  const [kg, setKg] = useState('')
  const [replacement, setReplacement] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const trend = useQuery({ queryKey: ['weight-trend'], queryFn: weightTrend })
  const mutation = useMutation({
    mutationFn: ({ kg, replace = false }: { kg: string; replace?: boolean }) => putWeight(today, kg, replace),
    onSuccess: async () => {
      setReplacement(null)
      setSaved(true)
      setKg('')
      await Promise.all([
        cache.invalidateQueries({ queryKey: ['weight-trend'] }),
        cache.invalidateQueries({ queryKey: ['targets'] }),
      ])
    },
    onError: (error, variables) => {
      if (error instanceof ApiError && error.status === 409) setReplacement(variables.kg)
    },
  })
  const all = [...(trend.data ?? [])].sort((a, b) => a.day.localeCompare(b.day))
  const kept = all.filter((p) => !p.flagged)
  const recent = kept.filter((p) => p.day > addDays(today, -84))
  return <section aria-label="Weight">
    <h2>Weight</h2>
    {kept.length > 0 && <p className="weight-now"><strong>{formatDec(kept.at(-1)!.trend)} kg</strong> <span>{changeText(recent, today)}</span></p>}
    {trend.isPending && <p role="status">Loading weight…</p>}
    {trend.error && <p role="alert">{trend.error.message}</p>}
    {trend.data?.length === 0 && <p>No weight yet. Weigh yourself in the morning, a few times a week.</p>}
    <form className="weight-form" onSubmit={(e) => {
      e.preventDefault()
      if (mutation.isPending) return
      setSaved(false)
      setReplacement(null)
      mutation.mutate({ kg: kg.trim().replace(',', '.') })
    }}>
      <label>Today's weight (kg)<input required inputMode="decimal" value={kg} disabled={mutation.isPending}
        onChange={(e) => { setKg(e.target.value); setReplacement(null); setSaved(false); mutation.reset() }} /></label>
      <Button type="submit" variant="secondary" disabled={mutation.isPending}>Log weight</Button>
    </form>
    {replacement && <div className="weight-replace" role="group" aria-label="Replace weight">
      <p>Replace today's weight?</p>
      <Button disabled={mutation.isPending} onClick={() => mutation.mutate({ kg: replacement, replace: true })}>Replace</Button>
      <Button variant="secondary" disabled={mutation.isPending} onClick={() => { setReplacement(null); mutation.reset() }}>Cancel</Button>
    </div>}
    {saved && <p role="status">Weight saved.</p>}
    {mutation.error && !replacement && <p role="alert">{mutation.error.message}</p>}
    {recent.length > 0 && <WeightChart points={recent} />}
    {all.length > 0 && <WeightTable points={all} />}
  </section>
}
