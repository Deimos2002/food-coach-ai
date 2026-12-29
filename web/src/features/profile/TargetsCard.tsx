import { useQuery } from '@tanstack/react-query'
import { ApiError, getTargets } from '../../lib/api'
import { localDay } from '../../lib/dates'
import { formatDec } from '../../lib/format'

export function TargetsCard() {
  const day = localDay()
  const { data, error, isPending } = useQuery({ queryKey: ['targets', day], queryFn: () => getTargets(day) })
  const missing = error instanceof ApiError && error.status === 404
  return <section className="targets">
    <h2>What it means for a day</h2>
    {isPending && <p role="status">Loading targets…</p>}
    {error && <p role={missing ? undefined : 'alert'}>{missing ? 'Save your height, birth year and weight to see your targets.' : error.message}</p>}
    {data && <dl className="rows">
      <div className="row"><dt>To eat</dt><dd>{formatDec(String(data.kcal), 0)} kcal</dd></div>
      <div className="row"><dt>Protein</dt><dd>{formatDec(String(data.protein_g), 0)} g</dd></div>
      <div className="row"><dt>What keeps your weight steady</dt><dd>{formatDec(String(data.maintenance_kcal), 0)} kcal</dd></div>
    </dl>}
  </section>
}
