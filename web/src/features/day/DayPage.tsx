import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { createMeal, getDay, getProduct, setDayStatus, setSkipped } from '../../lib/api'
import { localDay } from '../../lib/dates'
import { formatQuantity } from '../../lib/format'
import type { DayStatus, ItemView, MealType } from '../../lib/types'
import { TodayCoach } from '../coach/TodayCoach'
import { EditItemDialog } from './EditItemDialog'
import { MealCard } from './MealCard'
import { NextMeal } from './NextMeal'
import { Button } from '../../ui/Button'
import { DateSwitcher } from '../../ui/DateSwitcher'
import { Toast } from '../../ui/Toast'
import { toPicked } from '../add/food'
import { EnergyLine, Goals } from './Goals'
import { headline } from './headline'
import { MEAL_TYPES } from './mealFor'
import { DayPlate, PlateKey } from './Plate'
import { useNextMeal } from './useNextMeal'
import { WeekStrip } from './WeekStrip'
import './day.css'
import { NutrientPanel } from './NutrientPanel'

const STATUS_LABEL: Record<DayStatus, string> = {
  not_logged: 'Not logged',
  partial: 'Partial',
  complete: 'Complete ✓',
}

export interface DayPageProps {
  /** Called with the meal to add to. Defaults to opening the full-page Add route for that meal. */
  onAdd?: (mealId: number) => void
  /** The hour of the day, for the next meal. Defaults to the clock. */
  hour?: number
}

export function DayPage({ onAdd: onAddProp, hour = new Date().getHours() }: DayPageProps) {
  const params = useParams<{ day: string }>()
  const location = useLocation()
  const navigate = useNavigate()
  // On "/" (no :day param) the viewed day is "today" and must roll over at local midnight,
  // even if the tab has been open since before midnight. On "/day/:day" the day is fixed.
  const isToday = params.day === undefined
  const [today, setToday] = useState(localDay)
  useEffect(() => {
    if (!isToday) return
    const refresh = () => setToday(localDay())
    let timer: ReturnType<typeof setTimeout>
    const scheduleNextMidnight = () => {
      const now = new Date()
      const next = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 0, 0, 1)
      timer = setTimeout(() => {
        refresh()
        scheduleNextMidnight()
      }, next.getTime() - now.getTime())
    }
    scheduleNextMidnight()
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('focus', refresh)
    return () => {
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('focus', refresh)
    }
  }, [isToday])

  const day = isToday ? today : params.day
  const [editingItem, setEditingItem] = useState<ItemView | null>(null)
  const onAdd = onAddProp ?? ((mealId: number) => navigate(`/add/${day}/${mealId}`))
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['day', day], queryFn: () => getDay(day) })
  const invalidate = () => qc.invalidateQueries({ queryKey: ['day', day] })

  /**
   * Returning from "Create product" / OFF import with `{reopenMealId, productId}` in
   * location state (set by NewProductForm / OffImport via returnTarget): reopen
   * Add for that meal, pre-selected on the new product, instead of leaving the
   * user on a dead-end product detail page.
   */
  useEffect(() => {
    const state = location.state as { reopenMealId?: number; productId?: number } | null
    if (!state?.reopenMealId || !state.productId) return
    let active = true
    const { reopenMealId, productId } = state
    getProduct(productId)
      .then((p) => {
        if (!active) return
        navigate(`/add/${day}/${reopenMealId}`, { replace: true, state: { initialProduct: toPicked(p) } })
      })
      .catch(() => {
        if (!active) return
        navigate(`/add/${day}/${reopenMealId}`, { replace: true, state: { initialProduct: { product_id: productId, name: `Product #${productId}`, basis_unit: 'g', portions: [] } } })
      })
    navigate(location.pathname, { replace: true })
    return () => {
      active = false
    }
    // Runs once on mount only: deliberately not reacting to `location.state`, since the
    // `navigate(..., { replace: true })` above clears it and would otherwise re-trigger
    // this effect and cancel the in-flight getProduct before it resolves.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  /**
   * On "/", re-reads localDay() at the moment of the action. If it no longer matches the
   * rendered day (midnight passed since the last render/timer tick), refreshes instead of
   * acting on a meal id that belongs to the stale day.
   */
  const staleGuard = (): boolean => {
    if (!isToday) return false
    const now = localDay()
    if (now === day) return false
    setToday(now)
    return true
  }

  const guardedOnAdd = (mealId: number) => {
    if (staleGuard()) return
    onAdd(mealId)
  }

  const addMeal = useMutation({
    mutationFn: (mealType: MealType) => createMeal(day, mealType),
    onSuccess: (r) => onAdd(r.meal_id),
    onSettled: invalidate,
  })

  const guardedCreateMeal = (mealType: MealType) => {
    if (staleGuard()) return
    addMeal.mutate(mealType)
  }
  const status = useMutation({
    mutationFn: (s: 'complete' | 'partial') => setDayStatus(day, s),
    // The coach starts at three complete days, so it needs to hear about this one.
    onSettled: () => Promise.all([invalidate(), qc.invalidateQueries({ queryKey: ['coach-today'] })]),
  })
  const skip = useMutation({
    mutationFn: ({ mealId, skipped }: { mealId: number; skipped: boolean }) => setSkipped(mealId, skipped),
    onSettled: invalidate,
  })

  const data = query.data
  const now = localDay()
  const next = useNextMeal(day, data && data.status !== 'complete' && day === now ? data.meals : undefined, hour)
  const { tried, add, undo } = next
  const [bigPlate, setBigPlate] = useState(false)
  // The offer to undo goes away by itself; the foods stay under Meals.
  const { data: added, reset: forget } = add
  const items = data?.meals.flatMap((m) => m.items) ?? []
  const logged = items.length > 0
  const last = items.reduce<ItemView | undefined>((a, b) => (!a || b.logged_at > a.logged_at || (b.logged_at === a.logged_at && b.item_id > a.item_id) ? b : a), undefined)
  // Nothing logged on a day that is over is unknown, not zero: no figures then.
  const unknown = !logged && day < now
  const weekday = new Date(`${day}T12:00:00`).toLocaleDateString('en-GB', { weekday: 'long' })
  const show = (value: string) => {
    setToday(localDay())
    navigate(value === localDay() ? '/' : `/day/${value}`)
  }
  const error = query.error ?? addMeal.error ?? status.error ?? skip.error ?? undo.error
  return (
    <div className="split">
      <main className="lead">
        <header className="day-header">
          <DateSwitcher day={day} onChange={show} />
        </header>
        <WeekStrip day={day} onPick={show} />
        {error && <p role="alert">{error.message}</p>}
        {query.isPending && <p role="status">Loading...</p>}
        {data && <section className="lede" aria-label="Your day">
          <h1>{headline(data.goals.lines, { logged, past: day < now ? weekday : undefined })}</h1>
          {!unknown && <EnergyLine energy={data.goals.energy} today={day === now} />}
          {/* On a phone the meals are far below: what was added last, and the way to them, stay here. */}
          {last && <div className="last-added">
            <button type="button" onClick={() => setEditingItem(last)}>{`Last added: ${last.name.split(',')[0]}, ${formatQuantity(last.quantity)}. `}<u>Edit</u></button>
            <button type="button" onClick={() => {
              const meals = document.getElementById('meals')
              meals?.scrollIntoView({ behavior: 'smooth' })
              meals?.focus({ preventScroll: true })
            }}><u>{data.status === 'complete' ? 'All meals. Day complete' : 'All meals, finish the day'}</u></button>
          </div>}
          <div className={bigPlate ? 'plate-fold open' : 'plate-fold'}>
            <DayPlate plate={(tried ?? data).plate} meals={data.meals} />
            <PlateKey />
            <Button variant="ghost" aria-expanded={bigPlate} onClick={() => setBigPlate(!bigPlate)}>{bigPlate ? 'Smaller plate' : 'Larger plate and colours'}</Button>
          </div>
        </section>}
        {data && <NextMeal day={day} view={data} next={next} />}
        {data && day === now && <TodayCoach day={day} />}
      </main>
      <aside className="side" aria-label="Goals and meals">
        {data && <>
          {!unknown && <Goals title={`${day === now ? 'Today' : weekday} against your goals`} goals={data.goals} tried={tried?.goals} />}
          <h2 className="meals-title" id="meals" tabIndex={-1}>Meals</h2>
          {MEAL_TYPES.map((mt) => {
            const meal = data.meals.find((m) => m.meal_type === mt)
            return (
              <MealCard
                key={mt}
                mealType={mt}
                meal={meal}
                day={day}
                addLink={!onAddProp}
                busy={addMeal.isPending || skip.isPending}
                onAdd={() => (meal ? guardedOnAdd(meal.meal_id) : guardedCreateMeal(mt))}
                onSetSkipped={(mealId, skipped) => skip.mutate({ mealId, skipped })}
                onEditItem={setEditingItem}
              />
            )
          })}
          <p className="day-status">
            {data.status === 'complete' ? (
              <Button variant="secondary" type="button" disabled={status.isPending} onClick={() => status.mutate('partial')}>
                Reopen
              </Button>
            ) : (
              <Button variant="secondary" type="button" disabled={status.isPending || !logged} onClick={() => status.mutate('complete')}>
                Mark day complete
              </Button>
            )}
            <span>{logged ? STATUS_LABEL[data.status] : 'Add what you ate first.'}</span>
          </p>
          <NutrientPanel nutrients={data.nutrients} />
        </>}
      </aside>
      {added && <Toast key={added.ids[0]} onEnd={forget}>
        <span>Added to {added.meal}</span><Button variant="ghost" disabled={undo.isPending} onClick={() => undo.mutate(added.ids)}>Undo</Button>
      </Toast>}
      {editingItem && <EditItemDialog item={editingItem} day={day} onClose={() => setEditingItem(null)} />}
    </div>
  )
}
