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
    {data?.withheld && <p role="note" className="rule-note rule-note--unsure"><strong>No calorie target</strong>: {data.withheld} You can go on logging as before.</p>}
    {data && data.maintenance_kcal !== null && <>
      <dl className="rows">
        {data.kcal !== null && <div className="row"><dt>To eat</dt><dd>{formatDec(String(data.kcal), 0)} kcal</dd></div>}
        <div className="row"><dt>Protein</dt><dd>{formatDec(String(data.protein_g), 0)} g</dd></div>
        <div className="row"><dt>What keeps your weight steady</dt><dd>{formatDec(String(data.maintenance_kcal), 0)} kcal</dd></div>
      </dl>
      {data.floor && <p className="soft">Kept at {formatDec(String(data.kcal), 0)} kcal, the least the app suggests, so your weight will go down more slowly than you asked.</p>}
      {data.learned && <p className="soft">{data.learned.used
        ? `The steady figure is learned from your own meals and weight, give or take ${data.learned.plus_minus_kcal} kcal.`
        : `The steady figure is an estimate from your height, weight, age, sex and activity (the Mifflin-St Jeor formula), give or take ${data.learned.formula_plus_minus_kcal} kcal.`}</p>}
      {data.protein_reference_g !== undefined && <p className="soft">Protein is a goal the app sets, {formatDec(data.protein_per_kg ?? null)} g per kg of weight, to help keep muscle and stay full. The reference for adults is {data.protein_reference_g} g a day (0,83 g per kg, EFSA): under the goal but above that is not a lack of protein.</p>}
      <p className="soft">For healthy adults. If you are pregnant or breastfeeding, have an illness, or have had an eating disorder, ask a doctor or a dietitian for your figures.</p>
    </>}
  </section>
}
