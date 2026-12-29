import { Link } from 'react-router-dom'
import { formatDec, formatShareRange, sharePercent } from '../../lib/format'
import type { CoachSuggestion, Dec, FactSheet } from '../../lib/types'
import { factFigure } from './factFigure'

/** "Orange, flesh without skin, raw" is an orange. */
const short = (name: string) => name.split(',')[0]!
const width = (value: Dec | null, most: number) => ({ width: `${most > 0 ? Math.min(100, (Number(value ?? most) / most) * 100) : 0}%` })

/** The numbers an advice rests on, drawn: the swap before and after, or else where the nutrient came from. */
export function AdviceFigure({ suggestion, sheet }: { suggestion: CoachSuggestion; sheet: FactSheet }) {
  const facts = sheet.facts.filter((x) => suggestion.fact_ids.includes(x.id))
  const fact = facts.find((x) => x.contributors.length > 0)
  if (!fact || suggestion.kind === 'keep_going') return null
  const swapped = facts.flatMap((x) => x.swaps.map((swap) => ({ swap, of: x }))).find(({ swap }) => suggestion.swap_ids.includes(swap.id))
  if (swapped) {
    const { swap, of } = swapped
    const [unit, per] = swap.values.unit.split('/')
    const most = Math.max(Number(swap.values.from_lower), Number(swap.values.to_upper))
    const caption = `${factFigure(of).label} per ${per?.replace(/^100(?=\D)/, '100 ') ?? '100 g'}`
    const instead = of.contributors.find((x) => x.id === swap.for)
    return <figure className="advice-figure" aria-label={caption}>
      <figcaption>{caption}</figcaption>
      <ul>
        {instead && <li><span>{short(instead.name)}</span> <span className="bar" aria-hidden="true"><i style={width(swap.values.from_lower, most)} /></span><b>{formatDec(swap.values.from_lower)} {unit}</b></li>}
        <li>{swap.product_id === undefined ? <span>{swap.name}</span> : <Link to={`/products/${swap.product_id}`}>{swap.name}</Link>} <span className="bar new" aria-hidden="true"><i style={width(swap.values.to_upper, most)} /></span><b>{formatDec(swap.values.to_upper)} {unit}</b></li>
      </ul>
      {swap.at_store && <p className="soft">Sold at your store.</p>}
    </figure>
  }
  const top = fact.contributors.slice(0, 3)
  const most = Math.max(...top.map(({ share }) => Number(share[1] ?? share[0])))
  const caption = `Where the ${factFigure(fact).label.toLowerCase()} came from`
  return <figure className="advice-figure" aria-label={caption}>
    <figcaption>{caption}</figcaption>
    <ul>{top.map(({ id, name, share }) => <li key={id}>
      <span>{short(name)}</span> <span className="bar" aria-hidden="true"><i className="maybe" style={width(share[1], most)} /><i style={width(share[0], most)} /></span>
      <b>{Number(share[0]) === 0 && share[1] !== null ? `up to ${formatDec(sharePercent(share[1]), 0)} %` : formatShareRange(share)}</b>
    </li>)}</ul>
  </figure>
}
