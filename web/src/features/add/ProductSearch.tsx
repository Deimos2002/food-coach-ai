import { useQuery } from '@tanstack/react-query'
import { useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { recentItems, search, listSavedMeals, parseSentence } from '../../lib/api'
import { formatDec, formatRange, scaledTotal } from '../../lib/format'
import type { Dec, IsoDay, RuleVerdict, SavedMeal, SearchHit, SearchResult } from '../../lib/types'
import { Pill } from '../../ui/Pill'
import { Tabs } from '../../ui/Tabs'
import { FoodMark, SmallPlate } from '../day/Plate'
import { dishPlate } from '../day/plateGeometry'
import type { AddedItem } from './AddedFoods'
import './AddPage.css'
import { FoodRow, IconButton } from './FoodRow'
import { shownName, toPicked, type PickedProduct } from './food'
import { portionName, quantity, type QuantityValue } from './quantity'
import { ScanFood } from './ScanFood'
import { SentenceMeal } from './SentenceMeal'
import { useDebounced } from './useDebounced'
import type { OnTry } from './useTry'

function portionEnergy(kcal: Dec | null, amount: Dec) {
  const total = scaledTotal([{ lower: kcal, upper: kcal, grams: amount, baseGrams: '100' }])
  return formatRange(total.lower, total.upper, 'kcal')
}

/** What one tap adds: a usual helping, or 100 g. Over 200 g, a package is several helpings (as in services/phrases.py). */
function helping({ basis_unit, portions }: SearchResult): QuantityValue {
  const usual = portions.find((p) => p.kind !== 'package' || Number(p.amount) <= 200)
  return usual ? quantity(basis_unit, String(usual.amount), 'label_portion') : quantity(basis_unit, '100')
}

/** The end of the barcode, when another packet in the list has the same name and brand. */
function twinCode(food: SearchResult, all: SearchHit[]) {
  const twin = all.some((x) => x.type !== 'meal' && x.product_id !== food.product_id && shownName(x) === shownName(food) && x.brand === food.brand)
  return twin && food.barcode ? <span>barcode …{food.barcode.slice(-4)}</span> : null
}

const DEBOUNCE_MS = 200

/** Worth reading as a sentence: several words, or an amount. */
const MAY_BE_SENTENCE = /\d|\S\s+\S|,/
const STARTS_WITH_AMOUNT = /^(\d|(une?|deux|trois|quatre|demie?|an?|one|two|three|four|half)\s)/i

/** What a food's own page says about the rules, in one line, before it is added in one tap. */
const ruleLine = (rules?: RuleVerdict | null) => rules && rules.status !== 'ok'
  && <span className={`rule-line rule-line--${rules.status}`}>{rules.status === 'avoid' ? `Breaks your food rules: ${rules.reasons.join('; ')}` : 'Not sure it fits your food rules'}</span>

/** The French name, shown small beside an English display name. */
const frenchName = (r: { name: string; name_en?: string | null }) =>
  r.name_en && r.name_en !== r.name ? <span>{r.name}</span> : null

export interface ProductSearchProps {
  onPick: (p: PickedProduct) => void
  /** A dish was picked. */
  onPickMeal?: (templateId: number) => void
  onPickSaved?: (meal: SavedMeal) => void
  /** Turns on the one-tap "+"; true once the food is in. */
  onQuickAdd?: (food: PickedProduct, amount: QuantityValue) => Promise<boolean>
  /** Turns on scanning and typed sentences: called with the foods they add. */
  onAdded?: (items: AddedItem[]) => void
  /** Carried on the "Create product" link so a successful create can return here. */
  mealId?: number
  day?: IsoDay
  busy?: boolean
  /** Opens on the camera. */
  scan?: boolean
  /** The list to open on. */
  tab?: string
  /** " to lunch" */
  to?: string
  change?: string
  onTry?: OnTry
  /** Shown under the search box. */
  children?: ReactNode
}

export function ProductSearch({ onPick, onPickMeal, onPickSaved, onQuickAdd, onAdded, mealId, day, busy, scan = false, tab: first = 'Recent', to = '', change = '', onTry, children }: ProductSearchProps) {
  const [tab, setTab] = useState(first)
  const [chosen, setChosen] = useState<Record<number, QuantityValue>>({})
  const [q, setQ] = useState('')
  const term = useDebounced(q.trim(), DEBOUNCE_MS)
  const short = q.trim().length < 2
  const saved = useQuery({ queryKey: ['saved-meals'], queryFn: listSavedMeals, enabled: tab === 'Saved' })
  const recent = useQuery({ queryKey: ['recent'], queryFn: () => recentItems() })
  const results = useQuery({ queryKey: ['search', term], queryFn: () => search(term), enabled: term.length >= 2 })
  const input = useRef<HTMLInputElement>(null)
  const [scanning, setScanning] = useState(scan)
  const reads = onAdded !== undefined && mealId !== undefined && day !== undefined
  const sentence = useQuery({
    queryKey: ['parse', term],
    queryFn: () => parseSentence(term),
    enabled: reads && tab === 'Recent' && MAY_BE_SENTENCE.test(term),
    retry: false,
  })
  const foods = sentence.data ?? []
  const isSentence = !short && foods.some((food) => food.choices.length > 0) && (foods.length > 1 || STARTS_WITH_AMOUNT.test(term))
  const recents = short && tab === 'Recent'
  const error = tab === 'Saved' ? saved.error : recents ? recent.error : results.error

  const hits = (results.data ?? []).filter((r) => {
    if (tab === 'Dishes') return r.type === 'meal'
    if (tab === 'Fast food') return r.type === 'meal' ? r.chain !== null : (r.is_fast_food ?? r.brand !== null)
    return true
  })
  const savedMeals = (saved.data ?? []).filter((meal) => meal.name.toLowerCase().includes(q.trim().toLowerCase()))
  const says = tab === 'Saved' ? !saved.isPending && !error && !savedMeals.length && 'No saved meals found.'
    : recents ? !recent.isPending && !error && !recent.data?.length && 'Type above to add your first food.'
      : short ? 'Type a dish or a restaurant above.'
        : !results.isFetching && !error && !hits.length && !isSentence && 'No matches. Try another name or create a product.'

  const nextFood = () => {
    if (!q) return
    setQ('')
    input.current?.focus()
  }
  const quick = async (food: PickedProduct, amount: QuantityValue) => { if (await onQuickAdd!(food, amount)) nextFood() }

  if (scanning) {
    return <ScanFood onClose={() => setScanning(false)} onFound={(p) => { setScanning(false); onPick(toPicked(p)) }} />
  }
  return (
    <div className="product-search">
      <div className="say">
        <input ref={input} type="search" aria-label="Search food" placeholder={reads ? 'Salmon, lentils, an orange' : 'Search food'}
          value={q} maxLength={500} autoFocus={reads} autoComplete="off" onChange={(e) => setQ(e.target.value)} />
        {reads && <button type="button" aria-label="Scan a barcode" onClick={() => setScanning(true)}>
          <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M8 8v8M12 8v8M16 8v8" /></svg>
        </button>}
      </div>
      {children}
      {isSentence && reads && <SentenceMeal key={term} foods={foods} mealId={mealId} day={day} to={to} change={change} onTry={onTry} onAdded={onAdded} onDone={nextFood} />}
      {error && <p role="alert">{error.message}</p>}
      {!isSentence && <><Tabs items={['Recent', 'Dishes', 'Fast food', ...(onPickSaved ? ['Saved'] : [])].map((id) => ({ id, label: id === 'Recent' && !short ? 'All' : id }))} value={tab} onChange={setTab} />
      {(recent.isPending && recents || results.isFetching && !short || saved.isPending && tab === 'Saved') && <p role="status">Loading food...</p>}
      {says && <p className="soft">{says}</p>}
      {tab === 'Saved' ? <ul className="food-list" aria-label="Saved meals">
        {savedMeals.map((meal) => <FoodRow key={meal.id} name={meal.name} detail={<><span>{meal.items.map((x) => x.name.split(',')[0]).join(', ')}</span>{ruleLine(meal.rules)}</>}
          mark={<SmallPlate plate={dishPlate(meal.plate?.slices ?? [])} />} disabled={busy} onOpen={() => onPickSaved?.(meal)}>
          <IconButton icon="add" label={`Add ${meal.name}`} disabled={busy} onClick={() => onPickSaved?.(meal)} />
        </FoodRow>)}
      </ul> : recents ? <ul className="food-list" aria-label="Recent items">
        {recent.data?.map((r) => {
          const food = { ...toPicked({ ...r, portions: [] }), last_amount: r.last_amount, last_unit: r.last_unit }
          return <FoodRow key={r.product_id} name={food.name} onOpen={() => onPick(food)}
            mark={<FoodMark family={r.family} group={r.group} name={r.name} />}
            detail={<>{frenchName(r)}{r.brand && <span>{r.brand}</span>}<span>{formatDec(r.last_amount)} {r.last_unit}</span>{ruleLine(r.rules)}</>}>
            {onQuickAdd && <IconButton icon="add" label={`Add ${formatDec(r.last_amount)} ${r.last_unit} of ${food.name} again`} disabled={busy} onClick={() => void quick(food, quantity(r.last_unit, r.last_amount))} />}
          </FoodRow>
        })}
      </ul> : <ul className="food-list" aria-label="Search results">
        {hits.map((r) => {
          if (r.type === 'meal') {
            return <FoodRow key={`meal-${r.template_id}`} name={shownName(r)} onOpen={() => onPickMeal?.(r.template_id)}
              mark={<SmallPlate plate={dishPlate(r.plate?.slices ?? [])} />}
              detail={<>{frenchName(r)}<span>Dish</span>{r.chain && <span>{r.chain}</span>}{r.estimate && <span>Estimate</span>}</>} />
          }
          const food = toPicked(r)
          const amount = chosen[r.product_id] ?? helping(r)
          const choose = (value: QuantityValue) => setChosen((all) => ({ ...all, [r.product_id]: value }))
          return <FoodRow key={r.product_id} name={food.name} onOpen={() => onPick(food)}
            mark={<FoodMark family={r.family} group={r.group} name={r.name} />}
            detail={<>{frenchName(r)}{r.brand && <span>{r.brand}</span>}<span>{r.kcal_per_100 === null ? '?' : formatDec(r.kcal_per_100, 0)} kcal / 100 {r.basis_unit}</span>{twinCode(r, hits)}{ruleLine(r.rules)}</>}>
            {onQuickAdd && <IconButton icon="add" label={`Add ${formatDec(amount.amount)} ${amount.unit} of ${food.name}`} text={`${formatDec(amount.amount)} ${amount.unit}`} disabled={busy} onClick={() => void quick(food, amount)} />}
            {onQuickAdd && r.portions.length > 0 && <div className="food-amount">
              {r.portions.map((p) => <Pill key={p.label} selected={amount.source === 'label_portion' && amount.amount === String(p.amount)}
                onClick={() => choose(quantity(r.basis_unit, String(p.amount), 'label_portion'))}>{portionName(p, r.basis_unit)}</Pill>)}
              <Pill selected={amount.source === 'user_estimate'} onClick={() => choose(quantity(r.basis_unit, '100'))}>100 {r.basis_unit}</Pill>
              <small>{portionEnergy(r.kcal_per_100, amount.amount)}</small>
            </div>}
          </FoodRow>
        })}
      </ul>}</>}
      <Link className="create-link" to={mealId !== undefined && day ? `/products/new?meal=${mealId}&day=${day}` : '/products/new'}>Not found? Create product</Link>
    </div>
  )
}
