import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { addItems } from '../../lib/api'
import { formatDec } from '../../lib/format'
import { newKey } from '../../lib/idempotency'
import type { AddItemPayload, IsoDay } from '../../lib/types'
import type { AddedItem } from './AddedFoods'

export interface AddRow {
  /** Shown in the list of added foods. */
  name: string
  payload: AddItemPayload
}

/** Adds one or more foods to a meal in one go: all of them or none. */
export function useAddAll({ mealId, day, onAdded, onDone }: {
  mealId: number
  day: IsoDay
  onAdded?: (items: AddedItem[]) => void
  onDone?: () => void
}) {
  const qc = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ message: string; cause: unknown } | null>(null)
  // One key per content, kept until it is in: a retry after a lost answer adds nothing twice.
  const keys = useRef(new Map<string, string>())
  const running = useRef(false)

  /** True once the foods are in. */
  const add = async (rows: AddRow[]): Promise<boolean> => {
    if (running.current) return false
    running.current = true
    setBusy(true)
    setError(null)
    const foods = rows.map((row) => row.payload)
    const content = `${mealId}:${JSON.stringify(foods)}`
    if (!keys.current.has(content)) keys.current.set(content, newKey())
    let items: AddedItem[] | null = null
    try {
      const results = await addItems(mealId, foods, keys.current.get(content)!)
      items = results.map((result, n) => ({
        ...result, name: rows[n]!.name, amount: `${formatDec(foods[n]!.amount)} ${foods[n]!.unit}`,
      }))
      keys.current.clear() // the same foods again would be another helping
    } catch (cause) {
      const why = cause instanceof Error ? cause.message : 'could not add'
      setError({ message: rows.length === 1 ? why : `Nothing was added: ${why}`, cause })
    }
    running.current = false
    setBusy(false)
    if (items) {
      onAdded?.(items)
      onDone?.()
    }
    void qc.invalidateQueries({ queryKey: ['day', day] })
    void qc.invalidateQueries({ queryKey: ['recent'] })
    return items !== null
  }
  return { add, busy, error, reset: () => setError(null) }
}
