import './AddPage.css'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { getMealTemplate } from '../../lib/api'
import { formatRange, inputDec, scaledGrams, scaledTotal } from '../../lib/format'
import type { Dec, IsoDay, MealTemplate, Nutrient } from '../../lib/types'
import { Button } from '../../ui/Button'
import { FoodMark } from '../day/Plate'
import { RuleNote } from '../rules/RuleNote'
import type { AddedItem } from './AddedFoods'
import { FoodRow, IconButton } from './FoodRow'
import { shownName } from './food'
import { toDec, validAmount } from './quantity'
import { Stepper } from './Stepper'
import { useAddAll, type AddRow } from './useAddAll'
import { useTry, type OnTry } from './useTry'

const SHOWN: [Nutrient, string, string][] = [
  ['energy_kcal', 'Energy', 'kcal'],
  ['protein', 'Protein', 'g'],
  ['carbohydrate', 'Carbs', 'g'],
  ['fat', 'Fat', 'g'],
]

interface DishProps {
  mealId: number
  day: IsoDay
  /** " to lunch" */
  to?: string
  /** Size of the serving the grams start from. */
  scale?: Dec
  onTry?: OnTry
  onAdded?: (items: AddedItem[]) => void
  onClose: () => void
}

/** A dish to add: change the grams, drop ingredients, then add them all. On the Add page it is part of the page (`panel`); elsewhere it slides over it. */
export function MealTemplateSheet({ templateId, panel = false, ...dish }: DishProps & { templateId: number; panel?: boolean }) {
  const q = useQuery({ queryKey: ['meal-template', templateId], queryFn: () => getMealTemplate(templateId) })
  return <div className={panel ? 'dish-panel' : 'dish-panel side-panel'} role="dialog" aria-modal={!panel} aria-label="Add meal">
    <div className="food-head">
      <h2>{q.data ? shownName(q.data) : 'Dish'}</h2>
      <Button variant="secondary" onClick={dish.onClose}>{panel ? 'Change' : 'Close'}</Button>
    </div>
    {q.isPending && <p role="status">Loading food...</p>}
    {q.error && <p role="alert">{q.error.message}</p>}
    {q.data && <Ingredients t={q.data} {...dish} />}
  </div>
}

function Ingredients({ t, scale = '1', mealId, day, to = '', onTry, onClose, onAdded }: DishProps & { t: MealTemplate }) {
  const [grams, setGrams] = useState<string[]>(() => t.items.map((i) => inputDec(scaledGrams(i.grams, scale))))
  const [removed, setRemoved] = useState<Set<number>>(new Set())
  const { add, added, busy, error } = useAddAll({ mealId, day, onAdded, onDone: onClose })
  const dish = shownName(t)

  const parts = t.items.map((item, i) => ({ item, i, name: shownName(item) })).filter(({ i }) => !removed.has(i))
  const rows: AddRow[] = parts.map(({ item, i, name }) => ({
    id: String(i),
    name: `${dish}: ${name}`,
    payload: { product_id: item.product_id, amount: toDec(grams[i]!), unit: 'g', quantity_source: 'user_estimate', dish },
  }))
  const ok = rows.length > 0 && rows.every((row) => validAmount(row.payload.amount))
  useTry(ok ? rows.filter((row) => !added.has(row.id)).map((row) => row.payload) : [], onTry)
  const untouched = removed.size === 0 && t.items.every((item, i) => grams[i] === inputDec(item.grams))

  return <>
    {(t.chain || t.estimate) && <p className="soft">{t.chain && <span>{t.chain}</span>}{t.chain && t.estimate && ', '}{t.estimate && <span>Estimate</span>}</p>}
    <RuleNote rules={t.rules} />
    <ul className="food-list" aria-label="Ingredients">
      {parts.map(({ item, i, name }) => <FoodRow key={i} name={name} mark={<FoodMark family={item.family} group={item.group} name={item.name} />}>
        {added.has(String(i)) ? <small>Added</small> : <IconButton icon="remove" label={`Remove ${name}`} disabled={busy} onClick={() => setRemoved((r) => new Set(r).add(i))} />}
        <div className="food-amount">
          <Stepper name={name} label={`Grams of ${name}`} unit="g" value={grams[i]!} disabled={added.has(String(i))}
            onChange={(value) => setGrams((g) => g.map((v, j) => (j === i ? value : v)))} />
        </div>
      </FoodRow>)}
    </ul>
    <dl className="totals" data-testid="totals">
      {SHOWN.map(([n, label, unit]) => {
        const whole = t.totals[n]
        const total = untouched ? { lower: whole?.known ? whole.lower : null, upper: whole?.upper ?? null }
          : ok ? scaledTotal(parts.map(({ item, i }) => ({
            lower: item.nutrients[n]?.known ? item.nutrients[n]!.lower : null,
            upper: item.nutrients[n]?.upper ?? null,
            grams: toDec(grams[i]!),
            baseGrams: item.grams,
          })))
            : { lower: null, upper: null }
        return <div key={n}><dt>{label}</dt> <dd>{formatRange(total.lower, total.upper, unit)}</dd> </div>
      })}
    </dl>
    {error && <p role="alert">{error.message}</p>}
    <Button disabled={busy || !ok} onClick={() => void add(rows)}>Add{to}</Button>
  </>
}
