import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useRef, useState } from 'react'
import { deleteItem, getDay, useSavedMeal as applySavedMeal } from '../../lib/api'
import { inputDec } from '../../lib/format'
import { newKey } from '../../lib/idempotency'
import { startTimer, stopTimer } from '../../lib/trial'
import type { BlockedSavedItem, DayPicture, IsoDay, SavedMeal } from '../../lib/types'
import { Button } from '../../ui/Button'
import { Toast } from '../../ui/Toast'
import { gains } from '../day/gains'
import { AddedFoods, type AddedItem } from './AddedFoods'
import { AddFood, SuccessorButton } from './AddFood'
import './AddPage.css'
import { MealSwitch } from './MealSwitch'
import { MealTemplateSheet } from './MealTemplateSheet'
import { ProductSearch } from './ProductSearch'
import { type PickedProduct } from './food'
import { payloadOf, quantity, type QuantityValue } from './quantity'
import { useAddAll } from './useAddAll'
import { useTried } from './useTry'

export interface AddPageProps {
  mealId: number
  day: IsoDay
  onClose: () => void
  /** Offers the day's other meals; called with the meal to add to instead. */
  onMeal?: (mealId: number) => void
  /** Opens on the camera. */
  scan?: boolean
  /** Opens on this list. */
  tab?: string
  /** Opens on this food. */
  initialProduct?: PickedProduct
}

/** A food whose amount is being chosen. */
interface Open {
  food: PickedProduct
  start?: QuantityValue
  /** The food of a saved meal it takes the place of. */
  replaces?: number
}

export function AddPage({ mealId, day, onClose, onMeal, scan, tab, initialProduct }: AddPageProps) {
  const qc = useQueryClient()
  const { data: view, dataUpdatedAt } = useQuery({ queryKey: ['day', day], queryFn: () => getDay(day) })
  const { tried, onTry } = useTried(day)
  // Foods just added stay drawn until the day is read again, so the plate does not jump back.
  const [kept, setKept] = useState<{ picture?: DayPicture; at: number } | null>(null)
  const [timerStart] = useState(startTimer)
  const [open, setOpen] = useState<Open | null>(initialProduct ? { food: initialProduct } : null)
  const [templateId, setTemplateId] = useState<number | null>(null)
  // A new round starts the search afresh; going back from a food keeps it.
  const [round, setRound] = useState(0)

  const [added, setAdded] = useState<AddedItem[]>([])
  const [last, setLast] = useState<AddedItem[]>([])
  const forget = useCallback(() => setLast([]), [])
  const onAdded = (items: AddedItem[]) => {
    const fresh = items.filter((item) => !added.some((x) => x.item_id === item.item_id))
    setAdded([...added, ...fresh])
    setLast(fresh)
    setKept({ picture: tried, at: dataUpdatedAt })
    stopTimer(timerStart)
  }
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: ['day', day] }), qc.invalidateQueries({ queryKey: ['recent'] })])
  const undo = useMutation({
    mutationFn: async (ids: number[]) => { for (const id of ids) await deleteItem(id) },
    onSuccess: (_, ids) => {
      setAdded((items) => items.filter((item) => !ids.includes(item.item_id)))
      setLast([])
    },
    onSettled: refresh,
  })

  /** Saved foods that were retired since, still waiting for a choice. */
  const [replaced, setReplaced] = useState<{ meal: SavedMeal; items: BlockedSavedItem[] } | null>(null)
  // One key per tap on a saved meal, kept until all of it is in: a retry adds nothing twice.
  const savedTap = useRef<{ id: number; key: string } | null>(null)
  const saved = useMutation({
    mutationFn: (meal: SavedMeal) => applySavedMeal(meal.id, mealId, savedTap.current!.key),
    onSuccess: ({ added: ids, blocked }, meal) => {
      if (ids.length) onAdded(ids.map((item_id) => ({ item_id, name: null, nutrients: {} })))
      setReplaced(blocked.length ? { meal, items: blocked } : null)
      if (!blocked.length) savedTap.current = null
    },
    onSettled: refresh,
  })
  const addSaved = (meal: SavedMeal) => {
    if (saved.isPending) return
    if (savedTap.current?.id !== meal.id) savedTap.current = { id: meal.id, key: newKey() }
    saved.mutate(meal)
  }
  const chosen = (product_id: number) => {
    const items = replaced?.items.filter((x) => x.product_id !== product_id) ?? []
    setReplaced(replaced && items.length ? { ...replaced, items } : null)
    if (!items.length) savedTap.current = null
  }

  const adding = useAddAll({ mealId, day, onAdded, onDone: () => {
    if (!open) return
    if (open.replaces) chosen(open.replaces)
    setOpen(null)
    setRound(round + 1)
  } })
  const pick = (next: Open) => {
    adding.reset()
    setOpen(next)
  }
  const quickAdd = async (food: PickedProduct, start: QuantityValue) => {
    const ok = await adding.add([{ name: food.name, payload: payloadOf(food.product_id, start) }])
    // The form says what went wrong, and tries again with the same key.
    if (!ok) setOpen({ food, start })
    return ok
  }

  const meal = view?.meals.find((m) => m.meal_id === mealId)?.meal_type
  const to = meal ? ` to ${meal}` : ''
  const change = view && tried ? gains(view.goals.lines, tried.goals.lines) : ''
  const searching = open === null && templateId === null
  const meals = onMeal && <MealSwitch day={day} mealId={mealId} onSwitch={(id) => {
    savedTap.current = null
    onMeal(id)
  }} />

  return (
    <main className="add-page split" aria-label="Add food">
      <div className="lead">
        <header>
          <h1>What did you eat?</h1>
          <Button variant="secondary" onClick={onClose}>Done</Button>
        </header>
        {!searching && meals}
        {saved.error && <p role="alert">{saved.error.message}</p>}
        {searching && replaced?.items.map((item) => {
          const old = replaced.meal.items.find((x) => x.product_id === item.product_id)
          return <div key={item.product_id} role="alert" className="replaced">
            <p>{old?.name ?? 'A food'} was replaced since you saved this meal{item.successors.length ? '.' : ', and nothing took its place.'}</p>
            {item.successors.map((id) => <SuccessorButton key={id} id={id} onPick={(food) => pick({
              food, start: old && quantity(old.unit, inputDec(old.amount)), replaces: item.product_id,
            })} />)}
          </div>
        })}
        <div hidden={!searching}>
          <ProductSearch key={round} scan={scan && round === 0} tab={tab} onPick={(food) => pick({ food })} onPickMeal={setTemplateId} onPickSaved={addSaved} onQuickAdd={quickAdd}
            onAdded={onAdded} mealId={mealId} day={day} busy={adding.busy || saved.isPending} to={to} change={change} onTry={searching ? onTry : undefined}>
            {searching && meals}
          </ProductSearch>
        </div>
        {open && <AddFood food={open.food} start={open.start} adding={adding} to={to} change={change} onTry={onTry} onBack={() => setOpen(null)} />}
        {templateId !== null && <MealTemplateSheet panel templateId={templateId} mealId={mealId} day={day} to={to} onTry={onTry} onAdded={onAdded}
          onClose={() => setTemplateId(null)} />}
      </div>
      <AddedFoods items={added} view={view} tried={tried ?? (kept?.at === dataUpdatedAt ? kept.picture : undefined)} onUndo={undo.mutate} undoing={undo.isPending} error={undo.error?.message} />
      {last.length > 0 && <Toast key={last[0]!.item_id} onEnd={forget}>
        <span>Added {last.length === 1 && last[0]!.name ? [last[0]!.name, last[0]!.amount].filter(Boolean).join(', ') : `${last.length} foods`}</span>
        <Button variant="ghost" disabled={undo.isPending} onClick={() => undo.mutate(last.map((x) => x.item_id))}>Undo</Button>
      </Toast>}
    </main>
  )
}
