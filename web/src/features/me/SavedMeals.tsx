import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { listSavedMeals } from '../../lib/api'
import { SmallPlate } from '../day/Plate'
import { dishPlate } from '../day/plateGeometry'

/** Each saved meal with its plate; the page behind it gives the amounts. */
export function SavedMeals() {
  const { data, error } = useQuery({ queryKey: ['saved-meals'], queryFn: listSavedMeals })
  return <section aria-label="Saved meals">
    <h2>Saved meals</h2>
    {error && <p role="alert">{error.message}</p>}
    {data?.length === 0 && <p className="soft">None yet. Open a meal's options on Today and choose Save as meal.</p>}
    {data && data.length > 0 && <div className="rows">{data.map((meal) => <Link key={meal.id} className="saved-row" to="/saved">
      <SmallPlate plate={dishPlate(meal.plate.slices)} /><span>{meal.name} <small>{meal.items.map((x) => x.name.split(',')[0]).join(', ')}</small></span>
    </Link>)}</div>}
  </section>
}
