import { formatRange, scaledTotal } from '../../lib/format'
import { Link } from 'react-router-dom'
import { Button } from '../../ui/Button'
import { Card } from '../../ui/Card'
import './day.css'
import { useState } from 'react'
import type { IsoDay, ItemView, MealType, MealView } from '../../lib/types'
import { SaveMealDialog } from '../saved/SaveMealDialog'
import { ItemRow } from './ItemRow'
import { MEAL_NAMES as LABELS } from './mealFor'

export interface MealCardProps {
  mealType: MealType
  meal: MealView | undefined
  addLink?: boolean
  busy?: boolean
  onAdd: () => void
  onSetSkipped: (mealId: number, skipped: boolean) => void
  /** Tapping an item row. Omit to render rows without an edit affordance. */
  onEditItem?: (item: ItemView) => void
  /** Needed for the links to the Add page. */
  day?: IsoDay
}

/** Items sharing a dish become one group at the position of the first; others stay single. */
function groupByDish(items: ItemView[]): { dish: string | null; items: ItemView[] }[] {
  const groups: { dish: string | null; items: ItemView[] }[] = []
  for (const it of items) {
    const g = it.dish ? groups.find((x) => x.dish === it.dish) : undefined
    if (g) g.items.push(it)
    else groups.push({ dish: it.dish || null, items: [it] })
  }
  return groups
}

export function MealCard({ mealType, meal, busy = false, onAdd, onSetSkipped, onEditItem, day, addLink = true }: MealCardProps) {
  const [menuOpen, setMenuOpen] = useState(false)
  const [saving, setSaving] = useState(false)

  // A food without calories does not hide the others: the total is then "at least", and its row says why.
  const known = (meal?.items ?? []).flatMap((item) => (item.nutrients.energy_kcal?.known ? [item.nutrients.energy_kcal] : []))
  const total = scaledTotal(known.map(({ lower, upper }) => ({ lower, upper, grams: '1', baseGrams: '1' })))
  const energy = !known.length ? 'kcal not known' : formatRange(total.lower, known.length === meal!.items.length ? total.upper : null, 'kcal')
  return (
    <Card as="section" className="meal-card"><div data-testid={`meal-${mealType}`}>
      <h3>{LABELS[mealType]}</h3>
      {meal && meal.items.length > 0 && <p className="meal-energy" role="group" aria-label="Meal energy">{energy}</p>}
      {meal?.skipped && <p>Skipped</p>}
      {meal && meal.items.length > 0 && (
        <ul>
          {groupByDish(meal.items).map((g) =>
            g.dish === null ? (
              <ItemRow key={g.items[0]!.item_id} item={g.items[0]!} onEdit={onEditItem} />
            ) : (
              <li key={`dish-${g.items[0]!.item_id}`}>
                <h4>{g.dish}</h4>
                <ul>
                  {g.items.map((it) => (
                    <ItemRow key={it.item_id} item={it} onEdit={onEditItem} />
                  ))}
                </ul>
              </li>
            ),
          )}
        </ul>
      )}
      {meal && day && addLink ? <Link className="meal-add" aria-label={`Add to ${LABELS[mealType]}`} aria-disabled={busy} to={`/add/${day}/${meal.meal_id}`} onClick={(e) => {
        e.preventDefault()
        if (!busy) onAdd()
      }}><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" /></svg></Link> : <Button className="meal-add" variant="secondary" onClick={onAdd} disabled={busy} aria-label={`Add to ${LABELS[mealType]}`}><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" /></svg></Button>}
      {meal && (
        <>
          <Button className="meal-menu" variant="ghost" type="button" aria-label="Meal options" aria-expanded={menuOpen} onClick={() => setMenuOpen((o) => !o)}>
            ⋮
          </Button>
          {menuOpen && (
            <div className="meal-actions">
              {(meal.skipped || meal.items.length === 0) && <Button variant="secondary" type="button" onClick={() => onSetSkipped(meal.meal_id, !meal.skipped)} disabled={busy}>
                {meal.skipped ? 'Unmark skipped' : 'Mark skipped'}
              </Button>}
              <Button variant="secondary" type="button" onClick={() => setSaving(true)}>
                Save as meal
              </Button>
              {day && <Link className="ui-button ui-button--secondary" to={`/add/${day}/${meal.meal_id}`} state={{ tab: 'Saved' }}>Add saved meal</Link>}
            </div>
          )}
          {saving && <SaveMealDialog items={meal.items} onClose={() => setSaving(false)} />}
        </>
      )}
    </div></Card>
  )
}
