import { useState } from 'react'
import { formatRange } from '../../lib/format'
import type { IsoDay, ParsedFood } from '../../lib/types'
import { Button } from '../../ui/Button'
import { RuleNote } from '../rules/RuleNote'
import type { AddedItem } from './AddedTray'
import { useAddAll, type AddRow } from './useAddAll'

const validAmount = (s: string) => /^\d+([.,]\d+)?$/.test(s.trim()) && /[1-9]/.test(s)

/** The foods read in a typed sentence: check, correct, add them all. */
export function SentenceMeal({ foods, mealId, day, onAdded, onDone }: {
  foods: ParsedFood[]
  mealId: number
  day: IsoDay
  onAdded?: (item: AddedItem) => void
  onDone: () => void
}) {
  const [picked, setPicked] = useState<Record<number, number>>({})
  const [removed, setRemoved] = useState<Set<number>>(new Set())
  const [amounts, setAmounts] = useState<Record<string, string>>({})
  const { add, added, busy, error } = useAddAll({ mealId, day, onAdded, onDone })

  const lines = foods.map((food, i) => ({ food, i, choice: food.choices[picked[i] ?? 0] })).filter(({ i }) => !removed.has(i))
  const rows: AddRow[] = lines.flatMap(({ i, choice }) => (choice?.items ?? []).map((item, j) => {
    const id = `${i}:${picked[i] ?? 0}:${j}`
    const typed = amounts[id]
    return {
      id,
      name: choice!.dish ? `${choice!.dish}: ${item.name}` : item.name,
      payload: {
        product_id: item.product_id, unit: item.unit, ...(choice!.dish ? { dish: choice!.dish } : {}),
        // A corrected amount is the user's own figure: the guessed range no longer applies.
        ...(typed === undefined
          ? { amount: item.amount, lower: item.lower, upper: item.upper, quantity_source: item.quantity_source }
          : { amount: typed.trim().replaceAll(',', '.'), quantity_source: 'user_estimate' as const }),
      },
    }
  }))
  const ok = rows.length > 0 && rows.every((row) => validAmount(row.payload.amount))

  return <section className="sentence-meal" aria-label="Foods in your sentence">
    <ul>
      {lines.map(({ food, i, choice }) => <li key={i}>
        {!choice && <p>No match for “{food.text}”</p>}
        {choice && (food.choices.length > 1
          ? <select aria-label={`Food for ${food.text}`} value={picked[i] ?? 0} onChange={(e) => setPicked((p) => ({ ...p, [i]: Number(e.target.value) }))}>
            {food.choices.map((c, n) => <option key={n} value={n}>{c.label}</option>)}
          </select>
          : <strong>{choice.label}</strong>)}
        {choice && !food.sure && <small>Best guess for “{food.text}”</small>}
        {choice?.items.map((item, j) => {
          const id = `${i}:${picked[i] ?? 0}:${j}`
          return <label key={id}>
            <span>{choice.items.length > 1 || choice.dish ? item.name : 'Amount'}</span>
            <input type="text" inputMode="decimal" aria-label={`Amount of ${item.name}`} value={amounts[id] ?? item.amount} disabled={added.has(id)}
              onChange={(e) => setAmounts((a) => ({ ...a, [id]: e.target.value }))} /> {item.unit}
            {amounts[id] === undefined && item.lower !== null && item.lower !== item.upper && <small>{formatRange(item.lower, item.upper, item.unit)}</small>}
          </label>
        })}
        {choice?.rules && (choice.rules.status !== 'ok' || choice.rules.notes.length > 0) && <RuleNote rules={choice.rules} />}
        <Button variant="ghost" aria-label={`Remove ${choice?.label ?? food.text}`} disabled={busy} onClick={() => setRemoved((r) => new Set(r).add(i))}>Remove</Button>
      </li>)}
    </ul>
    {error && <p role="alert">{error}</p>}
    <Button disabled={busy || !ok} onClick={() => void add(rows)}>{rows.length === 1 ? 'Add it' : `Add all ${rows.length}`}</Button>
  </section>
}
