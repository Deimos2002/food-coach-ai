import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getDay } from '../../lib/api'
import type { IsoDay, MealType } from '../../lib/types'
import { Pill } from '../../ui/Pill'
import { MEAL_NAMES, MEAL_TYPES, mealFor } from '../day/mealFor'

/** Which meal the foods go to. */
export function MealSwitch({ day, mealId, onSwitch }: { day: IsoDay; mealId: number; onSwitch: (mealId: number) => void }) {
  const qc = useQueryClient()
  const view = { queryKey: ['day', day], queryFn: () => getDay(day) }
  const current = useQuery(view).data?.meals.find((m) => m.meal_id === mealId)?.meal_type
  const pick = useMutation({
    mutationFn: async (type: MealType) => mealFor(day, type, (await qc.fetchQuery(view)).meals),
    onSuccess: async (id) => {
      onSwitch(id)
      await qc.invalidateQueries({ queryKey: ['day', day] })
    },
  })
  if (!current && !pick.data) return null
  return <div className="meal-switch" role="group" aria-label="Meal">
    {MEAL_TYPES.map((type) => <Pill key={type} selected={type === current} onClick={() => { if (type !== current && !pick.isPending) pick.mutate(type) }}>{MEAL_NAMES[type]}</Pill>)}
    {pick.error && <p role="alert">{pick.error.message}</p>}
  </div>
}
