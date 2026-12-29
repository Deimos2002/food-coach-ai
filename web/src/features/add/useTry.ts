import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { tryFoods } from '../../lib/api'
import type { AddItemPayload, IsoDay } from '../../lib/types'
import { useDebounced } from './useDebounced'

export type OnTry = (foods: string) => void
const NONE = '[]'

/** Tells the page which foods to draw on the day before they are added. */
export function useTry(foods: AddItemPayload[], onTry?: OnTry) {
  const key = JSON.stringify(foods)
  useEffect(() => {
    if (!onTry || key === NONE) return
    onTry(key)
    return () => onTry(NONE)
  }, [key, onTry])
}

/** The day as it would be with the foods being tried. */
export function useTried(day: IsoDay) {
  const [foods, setFoods] = useState(NONE)
  const settled = useDebounced(foods, 250)
  const asked = foods !== NONE && settled !== NONE
  const { data } = useQuery({
    queryKey: ['day', day, 'try', settled],
    queryFn: () => tryFoods(day, JSON.parse(settled) as AddItemPayload[]),
    enabled: asked,
    retry: false,
    placeholderData: keepPreviousData,
  })
  return { tried: asked ? data : undefined, onTry: setFoods }
}
