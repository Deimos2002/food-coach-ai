import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { listSavedMeals, putSavedMealItems } from '../../lib/api'
import { formatDec } from '../../lib/format'
import type { SavedMeal } from '../../lib/types'
import { Button, PageHeader } from '../../ui'
import { Toast } from '../../ui/Toast'
import '../add/AddPage.css'
import { FoodRow, IconButton } from '../add/FoodRow'
import { FoodMark, SmallPlate } from '../day/Plate'
import { dishPlate } from '../day/plateGeometry'
import './saved.css'

export function SavedMealsPage() {
  const qc = useQueryClient()
  const { data, error } = useQuery({ queryKey: ['saved-meals'], queryFn: listSavedMeals })
  /** The meal as it was before its last food was taken out, for Undo. */
  const [removed, setRemoved] = useState<{ meal: SavedMeal; food: string } | null>(null)
  const forget = useCallback(() => setRemoved(null), [])
  const change = useMutation({
    mutationFn: ({ meal, without }: { meal: SavedMeal; without?: number }) => putSavedMealItems(meal.id,
      meal.items.filter((_, n) => n !== without).map(({ product_id, amount, unit }) => ({ product_id, amount, unit }))),
    onSuccess: (_, { meal, without }) => setRemoved(without === undefined ? null : { meal, food: meal.items[without]!.name }),
    onSettled: () => qc.invalidateQueries({ queryKey: ['saved-meals'] }),
  })
  const problem = error ?? change.error
  return <main className="saved-meals">
    <PageHeader title="Saved meals" />
    {problem && <p role="alert">{problem.message}</p>}
    {data?.length === 0 && <p className="soft">None yet. Open a meal's options on Today and choose Save as meal.</p>}
    {data?.map((meal) => <section key={meal.id}>
      <div className="saved-head"><SmallPlate plate={dishPlate(meal.plate.slices)} /><h2>{meal.name}</h2></div>
      <ul className="food-list">
        {meal.items.map((food, n) => <FoodRow key={n} name={food.name} detail={`${formatDec(food.amount)} ${food.unit}`}
          mark={<FoodMark family={food.family} group={food.group} name={food.name} />}>
          {/* A meal keeps its last food: without any it would add nothing. */}
          {meal.items.length > 1 && <IconButton icon="remove" label={`Remove ${food.name} from ${meal.name}`} disabled={change.isPending} onClick={() => change.mutate({ meal, without: n })} />}
        </FoodRow>)}
      </ul>
    </section>)}
    {removed && <Toast key={`${removed.meal.id} ${removed.meal.items.length}`} onEnd={forget}>
      <span>Removed {removed.food.split(',')[0]}</span>
      <Button variant="ghost" disabled={change.isPending} onClick={() => change.mutate({ meal: removed.meal })}>Undo</Button>
    </Toast>}
  </main>
}
