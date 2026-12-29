import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { addItem } from '../../lib/api'
import { newKey } from '../../lib/idempotency'
import type { AddItemPayload, IsoDay } from '../../lib/types'
import type { AddedItem } from './AddedFoods'

export interface AddRow {
  id: string
  /** Shown in the list of added foods. */
  name: string
  payload: AddItemPayload
}

/** Adds one or more foods to a meal, one after the other; a retry only sends the ones still missing. */
export function useAddAll({ mealId, day, onAdded, onDone }: {
  mealId: number
  day: IsoDay
  /** What went in, once per attempt, also when a later food failed. */
  onAdded?: (items: AddedItem[]) => void
  onDone?: () => void
}) {
  const qc = useQueryClient()
  const [added, setAdded] = useState<Set<string>>(new Set())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ message: string; cause: unknown } | null>(null)
  // One key per food and content: a retry after a failure re-sends the same keys, so foods
  // already added are not added twice.
  const keys = useRef(new Map<string, string>())
  const running = useRef(false)

  /** True once every food is in. */
  const add = async (rows: AddRow[]): Promise<boolean> => {
    if (running.current) return false
    running.current = true
    setBusy(true)
    setError(null)
    const inside = new Set(added)
    const items: AddedItem[] = []
    let failure: typeof error = null
    try {
      for (const row of rows) {
        if (inside.has(row.id)) continue
        const k = `${mealId}:${row.id}:${JSON.stringify(row.payload)}`
        if (!keys.current.has(k)) keys.current.set(k, newKey())
        const result = await addItem(mealId, row.payload, keys.current.get(k)!)
        items.push({ ...result, name: row.name })
        inside.add(row.id)
      }
    } catch (cause) {
      const why = cause instanceof Error ? cause.message : 'could not add'
      failure = { message: rows.length === 1 ? why : `Added ${inside.size} of ${rows.length} ingredients: ${why}`, cause }
    }
    running.current = false
    setBusy(false)
    setError(failure)
    // All in: the same foods again would be another helping.
    setAdded(failure ? inside : new Set())
    if (!failure) keys.current.clear()
    if (items.length) onAdded?.(items)
    if (!failure) onDone?.()
    // Show whatever was added, even when a later one failed.
    void qc.invalidateQueries({ queryKey: ['day', day] })
    void qc.invalidateQueries({ queryKey: ['recent'] })
    return !failure
  }
  return { add, added, busy, error, reset: () => setError(null) }
}
