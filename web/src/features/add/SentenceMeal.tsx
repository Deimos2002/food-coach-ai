import { useState } from 'react'
import { formatRange, inputDec } from '../../lib/format'
import type { IsoDay, ParsedFood } from '../../lib/types'
import { Button } from '../../ui/Button'
import { FoodMark } from '../day/Plate'
import { RuleNote } from '../rules/RuleNote'
import type { AddedItem } from './AddedFoods'
import { IconButton } from './FoodRow'
import { toDec, validAmount } from './quantity'
import { Stepper } from './Stepper'
import { useAddAll, type AddRow } from './useAddAll'
import { useTry, type OnTry } from './useTry'

/** The foods read in a typed sentence: check, correct, add them all. */
export function SentenceMeal({ foods, mealId, day, to, change, onTry, onAdded, onDone }: {
  foods: ParsedFood[]
  mealId: number
  day: IsoDay
  /** " to lunch" */
  to: string
  /** What they bring to the day's goals. */
  change: string
  /** Left out while another food is open. */
  onTry?: OnTry
  onAdded: (items: AddedItem[]) => void
  onDone: () => void
}) {
  const [picked, setPicked] = useState<Record<number, number>>({})
  const [removed, setRemoved] = useState<Set<number>>(new Set())
  const [amounts, setAmounts] = useState<Record<string, string>>({})
  const { add, added, busy, error } = useAddAll({ mealId, day, onAdded, onDone })

  const lines = foods.map((food, i) => ({ food, i, choice: food.choices[picked[i] ?? 0] })).filter(({ i }) => !removed.has(i))
  const idOf = (i: number, j: number) => `${i}:${picked[i] ?? 0}:${j}`
  const rows: AddRow[] = lines.flatMap(({ i, choice }) => (choice?.items ?? []).map((item, j) => {
    const typed = amounts[idOf(i, j)]
    return {
      id: idOf(i, j),
      name: choice!.dish ? `${choice!.dish}: ${item.name}` : item.name,
      payload: {
        product_id: item.product_id, unit: item.unit, ...(choice!.dish ? { dish: choice!.dish } : {}),
        // A corrected amount is the user's own figure: the guessed range no longer applies.
        ...(typed === undefined
          ? { amount: item.amount, lower: item.lower, upper: item.upper, quantity_source: item.quantity_source }
          : { amount: toDec(typed), quantity_source: 'user_estimate' as const }),
      },
    }
  }))
  const ok = rows.length > 0 && rows.every((row) => validAmount(row.payload.amount))
  useTry(ok ? rows.filter((row) => !added.has(row.id)).map((row) => row.payload) : [], onTry)

  return <section className="sentence-meal" aria-label="Foods in your sentence">
    <ul>
      {lines.map(({ food, i, choice }) => {
        const several = choice && (choice.items.length > 1 || choice.dish !== null)
        const only = several ? undefined : choice?.items[0]
        const guess = only && amounts[idOf(i, 0)] === undefined && only.lower !== null && only.lower !== only.upper
        return <li key={i} className="food-row">
          {only && <FoodMark family={only.family} group={only.group} name={only.name} />}
          <span className="food-name">
            {!choice && `No match for “${food.text}”`}
            {choice && (food.choices.length > 1
              ? <select aria-label={`Food for ${food.text}`} value={picked[i] ?? 0} onChange={(e) => setPicked((p) => ({ ...p, [i]: Number(e.target.value) }))}>
                {food.choices.map((c, n) => <option key={n} value={n}>{c.label}</option>)}
              </select>
              : <strong>{choice.label}</strong>)}
            {choice && (!food.sure || guess) && <> <small>
              {!food.sure && <span>Best guess for “{food.text}”</span>}
              {guess && <span>{formatRange(only.lower, only.upper, only.unit)}</span>}
            </small></>}
          </span>
          <IconButton icon="remove" label={`Remove ${choice?.label ?? food.text}`} disabled={busy} onClick={() => setRemoved((r) => new Set(r).add(i))} />
          {choice?.items.map((item, j) => <div key={idOf(i, j)} className="food-amount">
            {several && <><FoodMark family={item.family} group={item.group} name={item.name} /><span>{item.name}</span></>}
            <Stepper name={item.name} label={`Amount of ${item.name}`} unit={item.unit} value={amounts[idOf(i, j)] ?? inputDec(item.amount)}
              disabled={added.has(idOf(i, j))} onChange={(value) => setAmounts((a) => ({ ...a, [idOf(i, j)]: value }))} />
          </div>)}
          {choice?.rules && (choice.rules.status !== 'ok' || choice.rules.notes.length > 0) && <RuleNote rules={choice.rules} />}
        </li>
      })}
    </ul>
    {change && <p className="brings"><span>{change}</span></p>}
    {error && <p role="alert">{error.message}</p>}
    <Button disabled={busy || !ok} onClick={() => void add(rows)}>{rows.length === 1 ? 'Add it' : `Add all ${rows.length}`}{to}</Button>
  </section>
}
