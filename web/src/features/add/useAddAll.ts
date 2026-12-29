import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { addItem } from '../../lib/api'
import { newKey } from '../../lib/idempotency'
import type { AddItemPayload, IsoDay } from '../../lib/types'
import type { AddedItem } from './AddedTray'

export interface AddRow {
  id: string
  /** Shown in the list of added foods. */
  name: string
  payload: AddItemPayload
}

/** Adds several foods to a meal, one after the other; a retry only sends the ones still missing. */
export function useAddAll({ mealId, day, onAdded, onDone }: {
  mealId: number
  day: IsoDay
  onAdded?: (item: AddedItem) => void
  onDone: () => void
}) {
  const qc = useQueryClient()
  const [added, setAdded] = useState<Set<string>>(new Set())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // One key per row and content: a retry after a partial failure re-sends the same keys, so
  // foods already added are not added twice.
  const keys = useRef(new Map<string, string>())

  const add = async (rows: AddRow[]) => {
    setBusy(true)
    setError(null)
    let done = rows.filter((row) => added.has(row.id)).length
    try {
      for (const row of rows) {
        if (added.has(row.id)) continue
        const k = `${mealId}:${row.id}:${JSON.stringify(row.payload)}`
        if (!keys.current.has(k)) keys.current.set(k, newKey())
        const result = await addItem(mealId, row.payload, keys.current.get(k)!)
        onAdded?.({ ...result, name: row.name })
        done++
        setAdded((a) => new Set(a).add(row.id))
      }
      onDone()
    } catch (e) {
      setError(`Added ${done} of ${rows.length} ingredients: ${e instanceof Error ? e.message : 'could not add'}`)
      setBusy(false)
    } finally {
      // Show whatever was added, even when a later POST failed.
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['day', day] }),
        qc.invalidateQueries({ queryKey: ['recent'] }),
      ])
    }
  }
  return { add, added, busy, error }
}
