import { formatQuantity, formatRange, scaledTotal } from '../../lib/format'
import { localDay } from '../../lib/dates'
import type { DayPicture, DayView, ItemResult } from '../../lib/types'
import { Button } from '../../ui/Button'
import { EnergyLine, Goals } from '../day/Goals'
import { DayPlate, FoodMark } from '../day/Plate'
import { FoodRow } from './FoodRow'

/** A food that just went in. `name` is null when only the server knows it (a saved meal's foods). */
export type AddedItem = ItemResult & { name: string | null; amount?: string }

/** What just went in, each with a way back, and the day it fills up. */
export function AddedFoods({ items, view, tried, onUndo, undoing, error }: {
  items: AddedItem[]
  view?: DayView
  tried?: DayPicture
  onUndo: (ids: number[]) => void
  undoing: boolean
  error?: string
}) {
  const logged = new Map(view?.meals.flatMap((meal) => meal.items).map((item) => [item.item_id, item]))
  const total = scaledTotal(items.map((item) => {
    const energy = (logged.get(item.item_id) ?? item).nutrients.energy_kcal
    return { lower: energy?.known ? energy.lower : null, upper: energy?.known ? energy.upper : null, grams: '1', baseGrams: '1' }
  }))
  return <aside className={`side added-foods${items.length || tried ? '' : ' quiet'}`} aria-label="Your day">
    {items.length > 0 && <section aria-label="Added">
      <h2>Added <small aria-label="Added total">{formatRange(total.lower, total.upper, 'kcal')}</small></h2>
      <ul className="food-list">{items.map((item) => {
        const food = logged.get(item.item_id)
        const name = item.name ?? food?.name ?? 'Saved meal ingredient'
        return <FoodRow key={item.item_id} name={name} detail={food && formatQuantity(food.quantity)}
          mark={<FoodMark family={food?.family} group={food?.group} name={food?.name ?? name} />}>
          <Button variant="ghost" disabled={undoing} onClick={() => onUndo([item.item_id])} aria-label={`Undo ${name}`}>Undo</Button>
        </FoodRow>
      })}</ul>
      {error && <p role="alert">{error}</p>}
    </section>}
    {view && <>
      <DayPlate plate={(tried ?? view).plate} meals={view.meals} />
      <EnergyLine energy={view.goals.energy} tried={tried?.goals.energy} today={view.day === localDay()} />
      <Goals title="The day against your goals" goals={view.goals} tried={tried?.goals} />
    </>}
  </aside>
}
