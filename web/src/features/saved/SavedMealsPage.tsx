import { useQuery } from '@tanstack/react-query'
import { listSavedMeals } from '../../lib/api'
import { formatDec } from '../../lib/format'
import { PageHeader } from '../../ui'
import '../add/AddPage.css'
import { FoodRow } from '../add/FoodRow'
import { FoodMark, SmallPlate } from '../day/Plate'
import { dishPlate } from '../day/plateGeometry'
import './saved.css'

export function SavedMealsPage() {
  const { data, error } = useQuery({ queryKey: ['saved-meals'], queryFn: listSavedMeals })
  return <main className="saved-meals">
    <PageHeader title="Saved meals" />
    {error && <p role="alert">{error.message}</p>}
    {data?.length === 0 && <p className="soft">None yet. Open a meal's options on Today and choose Save as meal.</p>}
    {data?.map((meal) => <section key={meal.id}>
      <div className="saved-head"><SmallPlate plate={dishPlate(meal.plate.slices)} /><h2>{meal.name}</h2></div>
      <ul className="food-list">
        {meal.items.map((food, n) => <FoodRow key={n} name={food.name} detail={`${formatDec(food.amount)} ${food.unit}`}
          mark={<FoodMark family={food.family} group={food.group} name={food.name} />} />)}
      </ul>
    </section>)}
  </main>
}
