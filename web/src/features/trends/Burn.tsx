import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ApiError, getTargets } from '../../lib/api'
import { formatDec } from '../../lib/format'
import type { IsoDay } from '../../lib/types'

/** To the ten: the margin is far wider than that. */
const kcal = (n: number) => formatDec(String(Math.round(n / 10) * 10), 0)

/** The calories burned in a day: the formula's guess, and the user's own figure once it is learned. */
export function Burn({ day }: { day: IsoDay }) {
  const { data, error } = useQuery({ queryKey: ['targets', day], queryFn: () => getTargets(day), retry: false })
  const learned = data?.learned
  const steady = data?.maintenance_kcal ?? 0
  const ranges = learned ? [
    { name: 'Standard formula', middle: learned.formula_kcal, give: learned.formula_plus_minus_kcal },
    ...(learned.used ? [{ name: 'Yours', middle: steady, give: learned.plus_minus_kcal }] : []),
  ] : []
  const low = Math.min(...ranges.map((x) => x.middle - x.give)) - 60
  const high = Math.max(...ranges.map((x) => x.middle + x.give)) + 60
  const at = (n: number) => `${((n - low) / (high - low)) * 100}%`
  const ticks = Array.from({ length: Math.max(0, Math.floor(high / 200) - Math.ceil(low / 200) + 1) || 0 }, (_, n) => (Math.ceil(low / 200) + n) * 200)
  return <section aria-label="What you burn in a day">
    <h2>What you burn in a day</h2>
    {error && (error instanceof ApiError && error.status === 404
      ? <p>It takes your height, age and one weigh-in. <Link to="/profile">Set your targets</Link></p>
      : <p role="alert">{error.message}</p>)}
    {data && !learned && <p>{data.withheld}</p>}
    {learned && <>
      <p>{learned.used
        ? `About ${kcal(steady)} kcal, learned from your own meals and weight. That is a surer figure than the standard formula.`
        : `About ${kcal(steady)} kcal by the standard formula. Your own figure takes 10 complete days and 6 weigh-ins over four weeks. So far: ${learned.logged_days} and ${learned.weigh_ins}.`}</p>
      <div className="burn" role="img" aria-label={ranges.map((x) => `${x.name}: ${kcal(x.middle - x.give)} to ${kcal(x.middle + x.give)} kcal.`).join(' ')}>
        {ranges.map((x, n) => <div key={x.name} className={n ? 'yours' : undefined}>
          <p>{n ? `Yours after ${learned.logged_days} complete days` : x.name}, give or take {x.give}</p>
          <span><i style={{ left: at(x.middle - x.give), right: `calc(100% - ${at(x.middle + x.give)})` }} /><b style={{ left: at(x.middle) }} /></span>
        </div>)}
        <p className="burn-axis">{ticks.map((n) => <span key={n} style={{ left: at(n) }}>{kcal(n)}</span>)}</p>
      </div>
    </>}
  </section>
}
