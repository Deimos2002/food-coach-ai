import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { addItems, deleteItem, getMealIdeas, getMealTemplate } from '../../lib/api'
import { scaledGrams } from '../../lib/format'
import { newKey } from '../../lib/idempotency'
import type { DayView, IsoDay, MealIdea, MealType } from '../../lib/types'
import { mealFor } from './mealFor'
import { mealsToCome } from './mealsToCome'

/** The next meal, its ideas, the one being tried on the plate, and adding it. `meals` is undefined when there is nothing to plan. */
export function useNextMeal(day: IsoDay, meals: DayView['meals'] | undefined, hour: number) {
  const qc = useQueryClient()
  const open = meals ? mealsToCome(meals, hour) : []
  const [chosen, setChosen] = useState<MealType | null>(null)
  const meal = chosen && open.includes(chosen) ? chosen : open[0]
  // Under 'day' so that logging a food refreshes the ideas too.
  const ideas = useQuery({ queryKey: ['day', day, 'ideas', meal], queryFn: () => getMealIdeas(day, meal!), enabled: meal !== undefined, retry: false })
  const [picked, setPicked] = useState<number | null>(null)
  // A dish tried on one day is not tried on the next one shown, nor when coming back.
  const [shown, setShown] = useState(day)
  if (shown !== day) {
    setShown(day)
    setPicked(null)
    setChosen(null)
  }
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: ['day', day] }), qc.invalidateQueries({ queryKey: ['recent'] })])

  // The dish goes in whole or not at all. One key until it is in: a retry adds nothing twice.
  const keys = useRef(new Map<string, string>())
  const add = useMutation({
    mutationFn: async ({ idea, meal }: { idea: MealIdea; meal: MealType }) => {
      const dish = await getMealTemplate(idea.template_id)
      const mealId = await mealFor(day, meal, meals ?? [])
      const slot = `${mealId}:${idea.template_id}:${idea.scale}`
      if (!keys.current.has(slot)) keys.current.set(slot, newKey())
      const added = await addItems(mealId, dish.items.map((food) => ({
        product_id: food.product_id, amount: scaledGrams(food.grams, idea.scale), unit: 'g', quantity_source: 'user_estimate', dish: dish.name_en ?? dish.name,
      })), keys.current.get(slot)!)
      keys.current.clear()
      return { ids: added.map((x) => x.item_id), meal }
    },
    onSuccess: () => setPicked(null),
    onSettled: refresh,
  })
  const undo = useMutation({
    mutationFn: async (ids: number[]) => { for (const id of ids) await deleteItem(id) },
    onSuccess: () => add.reset(),
    onSettled: refresh,
  })
  return {
    open, meal, ideas, add, undo,
    choose: (type: MealType) => { setChosen(type); setPicked(null) },
    tried: ideas.data?.suggestions.find((x) => x.template_id === picked) ?? null,
    tryOn: (idea: MealIdea) => { add.reset(); setPicked(picked === idea.template_id ? null : idea.template_id) },
    cancel: () => { add.reset(); setPicked(null) },
  }
}
