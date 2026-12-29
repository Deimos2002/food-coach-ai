import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, getProduct } from '../../lib/api'
import { formatRange, inputDec, scaledTotal } from '../../lib/format'
import { Button } from '../../ui/Button'
import { FoodMark } from '../day/Plate'
import { RuleNote } from '../rules/RuleNote'
import { shownName } from './food'
import { toPicked, type PickedProduct } from './food'
import { payloadOf, quantity, toDec, validAmount, type QuantityValue } from './quantity'
import { QuantityForm } from './QuantityForm'
import type { useAddAll } from './useAddAll'
import { useTry, type OnTry } from './useTry'

/** What took the place of a retired food; only its number when it cannot be read. */
export function SuccessorButton({ id, onPick }: { id: number; onPick: (food: PickedProduct, known: boolean) => void }) {
  const { data, isPending } = useQuery({ queryKey: ['product', id], queryFn: () => getProduct(id), retry: false })
  return <Button variant="secondary" disabled={isPending}
    onClick={() => onPick(data ? toPicked(data) : { product_id: id, name: `Product #${id}`, basis_unit: 'g', portions: [] }, data !== undefined)}>
    {`Use ${data ? shownName(data) : `#${id}`}`}
  </Button>
}

function successorsOf(err: unknown): number[] {
  if (!(err instanceof ApiError) || err.status !== 422) return []
  const s = (err.body as { successors?: unknown } | null)?.successors
  return Array.isArray(s) ? s.filter((x): x is number => typeof x === 'number') : []
}

/** One food: how much of it, what that brings, then Add. */
export function AddFood({ food: first, start, adding, to, change, onTry, onBack }: {
  food: PickedProduct
  /** The amount to start from; otherwise the last one logged. */
  start?: QuantityValue
  adding: ReturnType<typeof useAddAll>
  /** " to lunch" */
  to: string
  /** What the amount brings to the day's goals. */
  change: string
  onTry: OnTry
  onBack: () => void
}) {
  const [food, setFood] = useState(first)
  const [qty, setQty] = useState(start ?? quantity(first.last_unit ?? first.basis_unit, inputDec(first.last_amount ?? '')))
  const info = useQuery({ queryKey: ['product', food.product_id], queryFn: () => getProduct(food.product_id), retry: false }).data
  const payload = payloadOf(food.product_id, qty)
  const ready = qty.unit !== '' && validAmount(qty.amount)
  useTry(ready ? [payload] : [], onTry)

  const successors = successorsOf(adding.error?.cause)
  const energy = info?.values?.energy_kcal
  const total = ready && energy?.known && qty.unit === info?.basis_unit
    ? scaledTotal([{ lower: energy.lower, upper: energy.upper, grams: toDec(qty.amount), baseGrams: '100' }]) : null

  return <form className="add-food" onSubmit={(e) => {
    e.preventDefault()
    if (qty.unit) void adding.add([{ id: String(food.product_id), name: food.name, payload }])
  }}>
    <div className="food-head">
      <FoodMark family={info?.family ?? food.family} group={info?.group ?? food.group} name={food.name} />
      <h2>{food.name}</h2>
      <Button variant="secondary" disabled={adding.busy} onClick={onBack}>Change</Button>
    </div>
    <RuleNote rules={info?.rules} />
    <QuantityForm value={qty} portions={food.portions.length ? food.portions : info?.portions ?? []} basisUnit={food.basis_unit} onChange={setQty} />
    {(total || change) && <p className="brings">{total && <b>{formatRange(total.lower, total.upper, 'kcal')}</b>}{change && <span>{change}</span>}</p>}
    {adding.error && (successors.length > 0
      ? <div role="alert" className="replaced">
        <p>This product was replaced</p>
        {successors.map((id) => <SuccessorButton key={id} id={id} onPick={(next, known) => {
          setFood(next)
          // Its own unit, or the user must choose.
          setQty((q) => ({ ...q, unit: known ? next.basis_unit : '' }))
          adding.reset()
        }} />)}
      </div>
      : <p role="alert">{adding.error.message}</p>)}
    <Button type="submit" disabled={adding.busy}>Add{to}</Button>
  </form>
}
